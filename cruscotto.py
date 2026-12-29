#!/usr/bin/env python3
"""Cruscotto grafico della Task Daily (bozza v0.3, rev0009, DA APPROVARE come parte della skill task-daily).

Legge SOLO i metadati locali dell'app Claude (nessuna chiamata a modelli, zero token):
  ~/Library/Application Support/Claude/claude-code-sessions/*/*/local_*.json
  ~/Library/Application Support/Claude/claude_desktop_config.json (gruppi della barra laterale)
Struttura: AREA (Cantieri, Progetti, ...) > COMMESSA o TEMA (gruppo della barra o cartella) > tessere.

Uso: python3 cruscotto.py [--ore 48] [--out cruscotto.html]
"""
import argparse, glob, hashlib, html, json, math, os, re, sys, threading, time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cache_ia  # noqa: E402
import piattaforma  # noqa: E402  macOS e Windows
import agenti  # noqa: E402  subagenti dai file locali (07/12/2026)

BASE = piattaforma.base_claude()
E = html.escape

ICONE = {
    "ai": '<path d="M7 7h10v10H7z"/><path d="M10 10h4v4h-4zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    "cantiere": '<path d="M3 21h18M6 21V9l6-5 6 5v12"/><path d="M10 21v-6h4v6"/>',
    "progetto": '<path d="M4 20 12 4l8 16"/><path d="M7 14h10"/><circle cx="12" cy="4" r="1.5"/>',
    "amministrazione": '<path d="M5 3h10l4 4v14H5z"/><path d="M8 11h8M8 15h8M8 19h5"/>',
    "casa": '<path d="M3 11 12 4l9 7"/><path d="M6 10v10h12V10"/>',
    "altro": '<path d="M3 7h7l2 2h9v11H3z"/>',
    "mia": '<path d="M4 4h16v16H4z"/><path d="M8 9h8M8 13h8M8 17h5"/>',
}
AREE = [("ai", "Sistema Claude e IA"), ("cantiere", "Cantieri"), ("progetto", "Progetti"),
        ("amministrazione", "Amministrazione"), ("casa", "Assistente e casa"), ("altro", "Non assegnate")]
NOMI = dict(AREE)


def _volumi_aree():
    """aree.txt accanto al programma: una riga per cartella, "<inizio del percorso> <area>", area tra
    cantiere, progetto, amministrazione, ai, casa. Esempio: /Volumes/Lavori cantiere"""
    out = []
    try:
        for l in piattaforma.leggi_testo(os.path.join(os.path.dirname(os.path.abspath(__file__)), "aree.txt")).splitlines():
            l = l.strip()
            if l and not l.startswith("#") and " " in l:
                pref, ar = l.rsplit(" ", 1)
                if ar in NOMI:
                    out.append((pref.strip().strip('"'), ar))
    except OSError:
        pass
    return out


VOLUMI_AREE = _volumi_aree()


def area(cwd, gruppo, titolo):
    g, c = (gruppo or "").lower(), cwd or ""
    if "home" in g or "assistente" in (titolo or "").lower():
        return "casa"
    for pref, ar in VOLUMI_AREE:  # cartelle di lavoro -> area, da aree.txt (vedi sotto)
        if piattaforma.comincia(c, pref):
            return ar
    if "claude" in g or "/.claude" in piattaforma.percorso(c):
        return "ai"
    return "altro"


def nome_cartella(cwd):
    """'/Volumes/Lavori/01_2026_Citta_Cliente_Opera' -> 'Cliente Opera' (toglie numero, anno e città iniziali)."""
    c = piattaforma.percorso(cwd).rstrip("/")
    parti = c.split("/")
    if c != (cwd or "").rstrip("/") or re.match(r"^[A-Za-z]:", c):  # Windows: la cartella con numero e anno, ovunque sia; altrimenti la prima dopo il disco
        num = [x for x in parti if re.match(r"^(#\s*)?\d+_\d{4}_", x)]
        utente = len(parti) > 3 and parti[1].lower() == "users"
        i = 4 if c.startswith("//") else 3 if utente else 1
        parti = ["", "", "", num[0] if num else parti[i] if len(parti) > i else parti[-1]]
    b = parti[3] if len(parti) > 3 else (parti[-1] if parti else "")
    b = re.sub(r"^(#\s*)?\d+_\d{4}_[^_]+_", "", b)
    return b.replace("_", " ").strip() or "Senza cartella"


def radice(cwd):
    """Disco o cartella principale di una cartella di lavoro: '/Volumes/X/...' -> 'X', la cartella utente -> 'Home'."""
    c = piattaforma.percorso(cwd).rstrip("/")
    if not c:
        return "Senza cartella"
    if piattaforma.comincia(cwd, os.path.expanduser("~")):
        return "Home"
    parti = c.split("/")
    if c.startswith("//"):  # Windows, cartella di rete: \\\\server\\condivisione
        return parti[3] if len(parti) > 3 else parti[2]
    if re.match(r"^[A-Za-z]:", c):
        return parti[0].upper()
    return parti[2] if parti[1:2] == ["Volumes"] and len(parti) > 2 else (parti[1] if len(parti) > 1 else c)


def chiave_gruppo(nome):
    """Chiave stabile (solo [a-z0-9_]) per un gruppo di Code."""
    return "g_" + hashlib.md5(nome.encode()).hexdigest()[:10]


def commessa(r):
    if r["gruppo"]:
        return r["gruppo"]
    if r["area"] in ("cantiere", "progetto", "amministrazione"):
        return nome_cartella(r["cwd"])
    return "Senza gruppo: da assegnare"


_SOGLIA = [0.0, {}]


def soglia_ctx(modello):
    """Soglia di compattazione automatica in token per un modello, da ~/.claude/settings.json (autoCompactWindow).
    Ritorna (token, stimata): con "auto" il valore vero non è leggibile in locale, si assume 400.000 (finestra da 1 M)."""
    p = os.path.expanduser("~/.claude/settings.json")
    try:
        mt = os.path.getmtime(p)
        if _SOGLIA[0] != mt:
            with open(p, encoding="utf-8") as f:
                _SOGLIA[1] = json.load(f)
            _SOGLIA[0] = mt
    except (OSError, ValueError):
        pass
    imp = _SOGLIA[1] if isinstance(_SOGLIA[1], dict) else {}
    v = ((imp.get("modelSettings") or {}).get(modello) or {}).get("autoCompactWindow", imp.get("autoCompactWindow"))
    if isinstance(v, (int, float)) and v > 0:
        return int(v), False
    return 400000, True


def calore_ctx(x):
    """Colore della striscia per quota di contesto sulla soglia: azzurro fino a metà, ocra all'80%, rosso al 100%."""
    tappe = [(0, (90, 140, 200)), (0.5, (90, 140, 200)), (0.8, (214, 160, 70)), (1, (217, 87, 60))]
    x = max(0, min(1, x))
    for (a, ca), (b, cb) in zip(tappe, tappe[1:]):
        if x <= b:
            k = (x - a) / (b - a)
            return "#%02x%02x%02x" % tuple(round(ca[i] + (cb[i] - ca[i]) * k) for i in range(3))
    return "#d9573c"


def calore(turni, massimo):
    x = 0 if massimo <= 1 else min(1, math.log1p(turni) / math.log1p(massimo))
    tappe = [(0, (90, 140, 200)), (0.5, (214, 160, 70)), (1, (217, 87, 60))]
    for (a, ca), (b, cb) in zip(tappe, tappe[1:]):
        if x <= b:
            k = (x - a) / (b - a)
            return "#%02x%02x%02x" % tuple(round(ca[i] + (cb[i] - ca[i]) * k) for i in range(3))
    return "#d9573c"


def gruppi():
    try:
        scopes = json.loads(piattaforma.leggi_testo(os.path.join(BASE, "claude_desktop_config.json")))["preferences"]["epitaxyPrefs"]["dframe-group-scopes"]
    except Exception:
        return {}
    m = {}
    for sc in (scopes.values() if isinstance(scopes, dict) else []):
        try:
            nomi = {g["id"]: str(g.get("name", "")) for g in sc.get("groups", []) if isinstance(g, dict) and "id" in g}
            for k, gid in (sc.get("assignments") or {}).items():
                m[str(k).split(":", 1)[-1]] = re.sub(r"^[^\w#]+", "", nomi.get(gid, "")).strip()
        except Exception:
            continue
    return m


_CACHE = {}
_LK = threading.RLock()  # pagina, stato.json e copia NAS leggono la stessa cache


CAMPI = ("remoteControlSpawn", "sessionId", "title", "cwd", "completedTurns", "lastActivityAt", "isArchived", "postTurnSummary",
         "cliSessionId", "lastAssistantCliSessionId", "interruptedAwaitingPerson")
ID_OK = re.compile(r"^local_[0-9a-fA-F-]{8,64}$")


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


def carica(ore, fissate=(), pers=None):
    with _LK:
        return _carica(ore, fissate, pers)


def _carica(ore, fissate=(), pers=None):
    global BASE, VOLUMI_AREE
    VOLUMI_AREE = _volumi_aree()  # riletto: si può cambiare senza riavvio
    BASE = piattaforma.base_claude()  # su Windows può cambiare (aggiornamento dell'app)
    pers = pers or {}
    soglia = time.time() * 1000 - ore * 3600 * 1000
    gmap, righe, visti = gruppi(), [], set()
    for f in piattaforma.trova(BASE, "claude-code-sessions", "*", "*", "local_*.json"):
        visti.add(f)
        # le schede pesano ~0,5 MB l'una (configurazione MCP): si salta senza aprirla quella non toccata nel periodo,
        # e si tiene in memoria quella già letta finché il file non cambia
        try:
            mt = os.path.getmtime(f)
        except OSError:
            continue
        sid = os.path.basename(f)[:-5]
        if mt * 1000 < soglia and sid not in fissate:
            continue
        if _CACHE.get(f, (None,))[0] != mt:
            try:
                d = json.loads(piattaforma.leggi_testo(f))
                if not isinstance(d, dict):
                    continue
            except Exception:
                continue
            v = {k: d.get(k) for k in CAMPI}
            figlie = []
            for n in [x for k in ("sideSessionNotes", "queuedSideSessionNotes") for x in (d.get(k) if isinstance(d.get(k), list) else [])]:
                if isinstance(n, dict) and isinstance(n.get("sessionId"), str) and n["sessionId"] not in figlie:
                    figlie.append(n["sessionId"])
            v["figlie"] = figlie
            _CACHE[f] = (mt, v)
        try:  # una scheda anomala non deve oscurare le altre
            r = riga(_CACHE[f][1], soglia, fissate, gmap, pers)
        except Exception:
            r = None
        if r:
            righe.append(r)
    for f in [k for k in list(_CACHE) if k not in visti]:  # schede cancellate
        _CACHE.pop(f, None)
    # madre di ciascuna sessione: la sessione che l'ha avviata (ne riceve i rapporti); a parità, la più recente
    madri = {}
    for d in sorted((v for _, v in list(_CACHE.values())), key=lambda v: _num(v.get("lastActivityAt"))):
        for fid in d.get("figlie") or []:
            if fid != d.get("sessionId"):
                madri[fid] = (str(d.get("sessionId")), str(d.get("title") or ""))
    for r in righe:
        r["madre"], r["madre_t"] = madri.get(r["id"], ("", ""))
    # figlie, nipoti...: senza gruppo proprio in Code e senza spostamento a mano, vanno nel gruppo del primo antenato
    # che ne ha uno (28/11/2026: le figlie finivano tra le "Non assegnate", lontane dalla madre)
    if (pers or {}).get("criterio") != "cartelle":
        per_id = {r["id"]: r for r in righe}
        sp = (pers or {}).get("sposta") or {}
        for r in righe:
            if r["gruppo"] or isinstance(sp.get(r["id"]), dict) or r["area"] != "altro":
                continue
            m, visti_m = r["madre"], set()
            while m and m not in visti_m:
                visti_m.add(m)
                g = gmap.get(m, "")
                if g or (m in per_id and per_id[m]["area"] != "altro"):
                    if m in per_id and per_id[m]["area"] != "altro":
                        r["area"], r["comm"] = per_id[m]["area"], per_id[m]["comm"]
                    else:
                        r["area"], r["comm"] = chiave_gruppo(g), g
                    r["eredita"] = True
                    break
                m = madri.get(m, ("", ""))[0]
    return righe


def riga(d, soglia, fissate, gmap, pers):
    sid = str(d.get("sessionId") or "")
    if not ID_OK.match(sid):
        return None
    ult = _num(d.get("lastActivityAt"))
    titolo = str(d.get("title") or "Senza titolo")
    fissa = sid in fissate
    if (ult < soglia and not fissa) or (d.get("isArchived") and not fissa):
        return None
    p = d.get("postTurnSummary")
    p = p if isinstance(p, dict) else {}
    azione = str(p.get("needs_action") or "")
    r = dict(id=sid, titolo=titolo, gruppo=gmap.get(sid, ""), cwd=str(d.get("cwd") or ""),
             turni=int(_num(d.get("completedTurns"))), ult=ult, stato=str(p.get("status_detail") or ""),
             azione=azione, archiviata=bool(d.get("isArchived")),
             attesa=False, guarda=False)
    # attesa vera: bloccata, interrotta in attesa di te, o "serve da te" che è una domanda,
    # una scelta o una richiesta di via libera; "pronta" o un'affermazione = solo "da guardare", in grigio
    bloccata = p.get("status_category") == "blocked" or bool(d.get("interruptedAwaitingPerson"))
    r["attesa"] = bloccata or domanda(azione)
    r["guarda"] = not r["attesa"] and (p.get("status_category") == "review_ready" or bool(azione))
    if (pers or {}).get("criterio") == "cartelle":  # aree = disco o cartella principale, sottogruppi = cartella di lavoro
        r["area"], r["comm"] = chiave_gruppo("d:" + radice(r["cwd"])), nome_cartella(r["cwd"])
        for pref, ar in VOLUMI_AREE:  # regole di aree.txt
            if r["cwd"] and piattaforma.comincia(r["cwd"], pref):
                r["area"] = ar
                break
    else:  # predefinito, portabile: le aree sono i gruppi della barra laterale di Code
        r["area"] = chiave_gruppo(r["gruppo"]) if r["gruppo"] else "altro"
        r["comm"] = r["gruppo"] or "Recenti"
    # spostamenti fatti a mano: valgono sulla regola automatica (prima la commessa, poi la singola sessione)
    sp = pers.get("sposta") or {}
    if isinstance(sp.get("c:" + r["comm"]), str):
        r["area"] = sp["c:" + r["comm"]]
    s1 = sp.get(sid)
    if isinstance(s1, dict):
        r["area"] = str(s1.get("area") or r["area"])
        r["comm"] = str(s1.get("comm") or r["comm"])
    rc = d.get("remoteControlSpawn") if isinstance(d.get("remoteControlSpawn"), dict) else {}
    r["prog"] = (cache_ia.progetto(str(d.get("cliSessionId") or "")) or "?") if rc.get("projectThreadChild") else ""
    # cache dei prompt solo per le sessioni recenti (12 ore): stima dalla coda del transcript
    r["cli"] = sorted({str(x) for x in (d.get("cliSessionId"), d.get("lastAssistantCliSessionId")) if x})
    r["cx"], r["cd"] = (None, None)
    r["ctx"], r["ctxm"] = cache_ia.contesto(str(d.get("lastAssistantCliSessionId") or d.get("cliSessionId") or ""))
    if ult >= time.time() * 1000 - 12 * 3600 * 1000:
        r["cx"], r["cd"] = cache_ia.scadenza(str(d.get("lastAssistantCliSessionId") or d.get("cliSessionId") or ""))
    return r


APPROVA = re.compile(r"approv|conferm|\bok\b|invi[oa]|install|applic|procedo|release|respingi|programma|lancio|sì o |«sì|sì,", re.I)


DATO = re.compile(r"(dammi|scrivi|aprire|apri la|rispondere ai|rispondi con|quando|generate|scegli|indica)\b", re.I)


DOMANDA = re.compile(r"\?|\boppure\b|\bscegli|\bdecid|\bconferm|\bapprov|\bautorizz|\bdimmi|\bdammi|\bindica|\brispond|\bvuoi\b|\bpreferisci|\bdai il via|\bvia libera|\bsì o no|\bdecision|\bok\b|\breply\b|\bor\b|\bsì\b", re.I)


def domanda(az):
    """Il testo "serve da te" chiede davvero qualcosa all'utente (domanda, scelta, dato, via libera)?"""
    return bool(az) and bool(DOMANDA.search(az))


def tipo_attesa(r):
    """'appr' = la sessione chiede un via libera (verde); 'risp' = chiede una risposta o un dato (giallo).
    Classificazione meccanica dal testo «serve da te» dell'app: può sbagliare, il testo resta visibile."""
    if not r["attesa"]:
        return "guarda" if r.get("guarda") else ""
    az = (r["azione"] or "").strip()
    if not domanda(az):  # bloccata su un'azione tua, senza domanda: "da fare", né giallo né verde
        return "fare"
    if DATO.match(az) or (" oppure " in az.lower() and not re.search(r"approv", az, re.I)):  # dato, azione tua o scelta fra alternative
        return "risp"
    return "appr" if APPROVA.search(az) else "risp"


def tessera(r, massimo, pers=None):
    parole = r["titolo"].split()
    testa, resto = " ".join(parole[:3]), " ".join(parole[3:])
    try:
        dt = datetime.fromtimestamp(r["ult"] / 1000)
    except (OverflowError, OSError, ValueError):
        dt = datetime.fromtimestamp(0)
    quando = dt.strftime("%d/%m %H:%M")
    gg = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"][dt.weekday()]
    pin = '<span class="pin">&#128204;</span>' if r.get("fissa") else ""
    ta = tipo_attesa(r)
    vis = (pers or {}).get("visti") or {}
    nv = int(r["ult"]) > max(_num(vis.get(r["id"], 0)), _num((pers or {}).get("visti_da", 0)))  # risultato nuovo non ancora aperto
    q = f'<span class="q" data-ms="{int(r["ult"])}" title="aspetta te da quando si è fermata">&#9203;</span>' if r["attesa"] else ""  # tempo di attesa, calcolato nella pagina
    # stato doppio: chiede un via libera E ha un'attesa aperta nel registro -> vince il verde, due pallini
    reg = any(v.get("sessione") == r["id"] for v in (pers or {}).get("_attese", []) if isinstance(v, dict))
    riga3 = ('<span class="ta appr">&#9679; da approvare</span>' if ta == "appr" else '<span class="ta risp">&#9679; attende risposta</span>' if ta == "risp"
             else "")
    if nv:
        riga3 += '<span class="ta nvt">da guardare</span>'

    if ta == "appr" and reg:
        riga3 += '<span class="ta risp">&#9679; attende risposta</span>'
    serve = f'<p class="serve">&#9656; {E(r["azione"])}</p>' if r["azione"] else ""
    nota = (pers or {}).get("note", {}).get(r["id"], "")
    nota_h = f'<p class="nota-t">&#9998; {E(nota)}</p>' if nota else ""
    for v in (pers or {}).get("_attese", []):  # registro delle attese della Task Daily
        if v.get("sessione") == r["id"]:
            ter = _num(v.get("termine_ms"))
            scad = ter and ter < time.time() * 1000
            nota_h += (f'<p class="att{" scad" if scad else ""}" title="registro delle attese della Task Daily">&#9203; {E(str(v.get("cosa", "")))}'
                       f' &middot; {"SCADUTA " if scad else "entro "}{datetime.fromtimestamp(ter / 1000).strftime("%d/%m %H:%M") if ter else "n.d."}</p>')
    arch = ' <span class="arch">archiviata</span>' if r.get("archiviata") else ""
    tok_h = ""
    if r.get("tok"):
        tok_h = f'<button class="tok rxb" data-t="{E(r["titolo"], quote=True)}" data-s="{E(json.dumps(r.get("rx_s", [])), quote=True)}" data-f="{E(json.dumps(r.get("rx_f", [])), quote=True)}" title="radiografia: cosa ha consumato questa sessione">&#9684; {mt(r["tok"])}'
        if r.get("tok_fam", 0) > r["tok"]:
            tok_h += f' &middot; con figlie {mt(r["tok_fam"])}'
        tok_h += " &#128300;</button>"
    ag_l = agenti.per_sessione(r.get("cli", []))  # subagenti delle ultime 24 ore
    ag_n = sum(1 for a in ag_l if a["lavora"])
    if ag_l:
        ag_d = [{"t": a["tipo"], "m": a["modello"], "c": a["cosa"][:80] if (pers or {}).get("_locale", True) else "", "w": a["modo"], "l": a["lavora"],
                 "d": int((a["t1"] or 0) - (a["t0"] or 0)), "i": a["inp"] + a["cw"] + a["cr"], "o": a["out"]} for a in ag_l[:30]]
        tok_h += (f'<button class="agb" data-a="{E(json.dumps(ag_d), quote=True)}" title="subagenti di questa sessione nelle ultime 24 ore'
                  f' (al lavoro = scritto negli ultimi 90 s)">&#9881; {str(ag_n) + " al lavoro" if ag_n else len(ag_l)}</button>')
    if r.get("prog"):  # nata da un thread dei Progetti (beta): "apri" la porta nella finestra principale
        arch += f' <span class="arch" title="sessione di un progetto di claude.ai: si apre nella finestra principale">progetto {E(r["prog"])}</span>'
    if r.get("madre_t"):
        nota_h = f'<p class="da">&#8627; avviata da {E(r["madre_t"])}</p>' + nota_h
    cx = f' data-cx="{int(r["cx"])}" data-cd="{int(r["cd"])}"' if r.get("cx") else ""
    i = E(r["id"], quote=True)
    ev = r["id"] in ((pers or {}).get("evidenziate") or [])
    sg = ((pers or {}).get("segnalate") or {}).get(r["id"])
    sg = sg if isinstance(sg, dict) else None
    if sg:
        nota_h += (f'<p class="seg">&#9670; segnalata da {E(str(sg.get("da") or "Claude"))}'
                   + (f': {E(str(sg.get("motivo")))}' if sg.get("motivo") else "")
                   + f' <button class="sgx live" data-id="{E(r["id"], quote=True)}" title="togli la segnalazione">&#10005;</button></p>')
    ctx_pc, ctx_col, ctx_h = 0, "var(--bd)", ""
    if r.get("ctx"):
        sg_t, sg_st = soglia_ctx(r.get("ctxm") or "")
        ctx_pc = round(100 * r["ctx"] / sg_t)
        ctx_col = calore_ctx(r["ctx"] / sg_t)
        ctx_h = (f'<span class="ctxp" title="contesto: {r["ctx"] // 1000} k token su {sg_t // 1000} k di soglia di compattazione'
                 f'{" (soglia stimata)" if sg_st else ""}{" | compattazione vicina" if ctx_pc >= 85 else ""}">{ctx_pc}%</span>')
    return f'''<details class="t{' lav' if r.get('lav') else ''}{' attesa' if r['attesa'] else ''}{' fatto' if r.get('fatto') else ''}{' ev' if ev else ''}{' sc' if sg else ''}{' ' + ta if ta else ''}{' doppio' if ta == 'appr' and reg else ''}{' nv' if nv else ''}{' cpa' if ctx_pc >= 85 else ''}" draggable="true" data-k="{i}" data-u="{int(r['ult'])}" data-n="{r['turni']}" data-a="{1 if r['attesa'] else 0}" data-ag="{ag_n}" data-tt="{E(r['titolo'].lower(), quote=True)}"{cx} style="--c:{ctx_col}">
<summary><div class="top"><svg viewBox="0 0 24 24">{ICONE.get(r['area'], ICONE['mia'])}</svg><span class="cache" title="cache dei prompt (stima)"></span>{ctx_h}{pin}{q}</div>
<h4>{E(testa)}<span class="rest"> {E(resto)}</span>{arch}</h4><p class="sub">{E(resto)}</p>{serve}{nota_h}
<span class="dt"><span class="aperta" title="finestra aperta"><svg class="pc" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/></svg></span>{gg} {dt.strftime("%d/%m/%Y")} &middot; {dt.strftime("%H:%M")}{riga3}{tok_h}</span><span class="m"><span class="aperta" title="finestra aperta"><svg class="pc" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/></svg></span>{r['turni']} turni &middot; {quando}{riga3}{tok_h}</span></summary>
<div class="d"><p>{E(r['stato']) or 'Nessun riepilogo.'}</p>
<a class="btn apri" href="claude://claude.ai/epitaxy/{i}" data-id="{i}" data-t="{E(r['titolo'], quote=True)}" data-m="qui" title="porta avanti la sua finestra, se c'è; altrimenti la apre nella finestra principale">&#8599; apri</a><a class="btn2 apri" href="claude://claude.ai/epitaxy/{i}" data-id="{i}" data-t="{E(r['titolo'], quote=True)}" data-m="nuova" title="apre la sessione in una nuova finestra">&#10697; nuova finestra</a>
<button class="fx live" title="fissa: la tiene sempre in In corso, anche dopo 12 ore" data-id="{i}" data-on="{'0' if r.get('fissa') else '1'}">{'&#128204; togli' if r.get('fissa') else '&#128204; fissa'}</button>
<button class="ok live" data-id="{i}" data-u="{'' if r.get('fatto') else int(r['ult'])}">{'&#8634; riapri' if r.get('fatto') else '&#10003; fatto'}</button>
<button class="nt live" data-id="{i}" data-v="{E(nota, quote=True)}">&#9998; nota</button>
<button class="evb live" data-id="{i}" data-on="{'0' if ev else '1'}">{'&#9679; togli evidenza' if ev else '&#9679; evidenzia'}</button></div></details>'''


def albero(rr, massimo, pers):
    """Tessere in famiglie: la madre, e sotto, collegate da un ramo, le figlie presenti nello stesso gruppo."""
    ids = {r["id"] for r in rr}
    figli = {}
    for r in rr:
        if r.get("madre") in ids:
            figli.setdefault(r["madre"], []).append(r)

    def nodo(r, visti):
        ff = [f for f in figli.get(r["id"], []) if f["id"] not in visti]
        if not ff:
            return tessera(r, massimo, pers)
        visti |= {f["id"] for f in ff}
        rami = "".join(f'<div class="ramo">{nodo(f, visti)}</div>' for f in ff)
        return (f'<div class="fam" data-u="{int(r["ult"])}" data-n="{r["turni"]}" data-a="{1 if r["attesa"] else 0}" data-tt="{E(r["titolo"].lower(), quote=True)}">'
                f'{tessera(r, massimo, pers)}<div class="rami">{rami}</div></div>')
    visti = set()
    out = []
    for r in [r for r in rr if r.get("madre") not in ids or r["madre"] == r["id"]] + rr:  # poi i cicli madre/figlia
        if r["id"] in visti:
            continue
        visti.add(r["id"])
        out.append(nodo(r, visti))
    return "".join(out)


def in_ordine(elementi, chiave, salvato):
    """Prima gli elementi nell'ordine salvato a mano, poi i nuovi nell'ordine predefinito."""
    pos = {k: i for i, k in enumerate(salvato or [])}
    return sorted(elementi, key=lambda e: pos.get(chiave(e), len(pos)))


RX_CSS = """
#rx{position:fixed;top:0;right:0;bottom:0;width:min(600px,100vw);background:var(--pan);border-left:1px solid var(--bd);box-shadow:-6px 0 18px rgba(0,0,0,.35);z-index:60;overflow:auto;padding:10px 14px 30px;transform:translateX(105%);transition:transform .2s ease;font-size:13px;color:var(--tx2)}
#rx.on{transform:none}
#rx h3{font-size:14px;color:var(--tx);margin:14px 0 4px;font-weight:600}
#rx .rxh{display:flex;gap:8px;align-items:flex-start;position:sticky;top:-10px;background:var(--pan);padding:6px 0;z-index:1}
#rx .rxh b{flex:1;color:var(--tx);font-size:15px}
#rx .rxo{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
#rx table{border-collapse:collapse;width:100%}
#rx td{border-bottom:1px solid var(--bd);padding:3px 4px;vertical-align:top}
#rx td.n{text-align:right;white-space:nowrap;color:var(--tx)}
#rx .bb{height:9px;background:var(--tx2);opacity:.55;border-radius:2px;min-width:1px}
#rx .comp{display:flex;height:16px;border-radius:3px;overflow:hidden;margin:6px 0}
#rx .comp i{display:block;height:100%}
#rx .lgc{display:inline-flex;align-items:center;gap:4px;margin-right:12px}
#rx .lgc i{width:10px;height:10px;display:inline-block;border-radius:2px}
#rx .rxn{font-size:12px;color:var(--tx2);margin:4px 0}
#rx svg{width:100%;height:90px;display:block}
.tok.rxb{cursor:pointer;border:1px solid var(--bd);border-radius:4px;padding:0 4px}
.tok.rxb:hover{color:var(--tx);border-color:var(--tx2)}
"""
RX_HTML = """<aside id="rx" aria-label="radiografia dei consumi"><div class="rxh"><b id="rxt">radiografia</b><button id="rxx" title="chiudi">&#10005;</button></div>
<div class="rxo"><label>periodo <select id="rxp"><option value="P">come la pagina</option><option value="24">24 ore</option><option value="168">7 giorni</option><option value="720">30 giorni</option><option value="0">tutta la sessione</option></select></label>
<label title="somma anche le sessioni avviate da questa (figlie, nipoti)"><input type="checkbox" id="rxf"> con figlie e nipoti</label></div><div id="rxc"></div></aside>"""
RX_JS = r"""
(function(){
const rx=document.getElementById("rx");if(!rx)return;let cur=null,nGiro=0;
const COL={"scrittura delle risposte":"#c9824a","rilettura del contesto":"#6b8fb3","materiale nuovo":"#8aa86b","ricarica della cache":"#b35f5f"};
const SPIEGA={"scrittura delle risposte":"il testo e il codice che Claude scrive (costa 5 volte l'input)","rilettura del contesto":"a ogni risposta Claude rilegge tutta la conversazione dalla cache: più è lunga, più costa","materiale nuovo":"quello che entra nel contesto: tuoi messaggi, file letti, risultati di comandi e strumenti, skill","ricarica della cache":"tutto il contesto riscritto da capo: avvio, pausa oltre un'ora, compattazione"};
function mt(x){return x>=1e6?(x/1e6).toFixed(1).replace(".",",")+" M":(x/1e3).toFixed(0)+" k";}
function esc(t){return String(t).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}
function dt(s){const d=new Date(s*1000);return d.toLocaleDateString("it-IT",{day:"2-digit",month:"2-digit"})+" "+d.toLocaleTimeString("it-IT",{hour:"2-digit",minute:"2-digit"});}
function carica(){
 if(!cur)return;const fam=document.getElementById("rxf").checked;const g=fam?cur.f:cur.s;
 let o=document.getElementById("rxp").value;if(o==="P")o=String(ORE_P);
 document.getElementById("rxt").textContent=cur.t;const c=document.getElementById("rxc");c.innerHTML='<p class="rxn">analisi in corso...</p>';
 const giro=++nGiro;  // se nel frattempo si apre un'altra sessione, la risposta vecchia non si disegna
 fetch("/radiografia.json?ore="+o+"&g="+encodeURIComponent(JSON.stringify(g))).then(r=>r.json()).then(R=>{if(giro===nGiro)disegna(R,fam,g.length);}).catch(e=>{if(giro===nGiro)c.innerHTML='<p class="rxn">errore: '+esc(e)+'</p>';});
}
function disegna(R,fam,ng){
 const c=document.getElementById("rxc"),T=R.tot.peso||1;let h="";
 R.sub=R.sub||[];R.turni=R.turni||[];
 h+='<h3>'+mt(R.tot.peso)+' token equivalenti</h3><p class="rxn">'+R.tot.n+' risposte del modello &middot; '+R.nturni+' tuoi messaggi &middot; output '+mt(R.tot.out)+' &middot; scritti in cache '+mt(R.tot.cw)+' &middot; letti dalla cache '+mt(R.tot.cr)+'</p>';
 h+='<h3>Di cosa è fatto il consumo</h3><div class="comp">';
 for(const k in COL){const v=R.comp[k]||0;if(v>0)h+='<i style="width:'+(100*v/T)+'%;background:'+COL[k]+'" title="'+k+' '+mt(v)+'"></i>';}
 h+='</div><table>';
 for(const k in COL){const v=R.comp[k]||0;h+='<tr><td><span class="lgc"><i style="background:'+COL[k]+'"></i>'+k+'</span><div class="rxn">'+SPIEGA[k]+'</div></td><td class="n">'+mt(v)+'</td><td class="n">'+(100*v/T).toFixed(0)+'%</td></tr>';}
 h+='</table>'+(R.sub.length?'<p class="rxn">comprende il lavoro interno dei subagenti, che sotto ha una riga sola</p>':'');
 const rc=R.ricariche||{};if((rc.pausa||0)+(rc.compattazione||0)>0)h+='<p class="rxn">ricariche: dopo pause oltre 1 ora '+mt(rc.pausa||0)+' &middot; dopo compattazioni '+mt(rc.compattazione||0)+' &middot; avvio '+mt(rc.avvio||0)+'</p>';
 h+='<h3>Cosa ha pesato</h3><table>';const mx=R.cause.length?R.cause[0][1]:1;
 R.cause.forEach(([k,v])=>{h+='<tr><td>'+esc(k)+'<div class="bb" style="width:'+(100*v/mx)+'%"></div></td><td class="n">'+mt(v)+'</td><td class="n">'+(100*v/T).toFixed(1).replace(".",",")+'%</td></tr>';});
 h+='</table><p class="rxn">"materiale nuovo" diviso fra le cause in proporzione a quanto testo ognuna ha portato nel contesto (stima)</p>';
 if(fam&&ng>1){h+='<h3>Per sessione</h3><table>';R.gruppi.slice().sort((a,b)=>b.peso-a.peso).forEach(x=>{h+='<tr><td>'+esc(x.t)+'</td><td class="n">'+mt(x.peso)+'</td><td class="n">'+(100*x.peso/T).toFixed(0)+'%</td></tr>';});h+='</table>';}
 if(R.contesto.length>1){const P=R.contesto,x0=P[0][0],x1=P[P.length-1][0]||x0+1,ym=Math.max(...P.map(p=>p[1]))||1;
  const pts=P.map(p=>((p[0]-x0)/(x1-x0||1)*600).toFixed(1)+","+(88-p[1]/ym*84).toFixed(1)).join(" ");
  h+='<h3>Lunghezza della conversazione</h3><p class="rxn">token di contesto a ogni risposta (massimo '+mt(ym)+'): le cadute sono le compattazioni; più la linea è alta, più costa ogni risposta</p><svg viewBox="0 0 600 90" preserveAspectRatio="none"><polyline points="'+pts+'" fill="none" stroke="#6b8fb3" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg><p class="rxn">'+dt(x0)+' &rarr; '+dt(x1)+'</p>';}
 if(R.turni.length){h+='<h3>Le richieste più care</h3><table>';R.turni.forEach(t=>{h+='<tr><td>'+esc(t.t)+'<div class="rxn">'+(t.ts?dt(t.ts):"")+' &middot; '+t.n+' risposte'+(fam&&ng>1?' &middot; '+esc(t.s):'')+'</div></td><td class="n">'+mt(t.peso)+'</td></tr>';});h+='</table><p class="rxn">costo di tutto il lavoro seguito a quel messaggio, fino al messaggio successivo</p>';}
 if(R.sub.length){h+='<h3>Subagenti</h3><table>';R.sub.forEach(x=>{h+='<tr><td>'+esc(x.tipo)+': '+esc(x.d)+'<div class="rxn">'+x.n+' risposte'+(fam&&ng>1?' &middot; '+esc(x.s):'')+'</div></td><td class="n">'+mt(x.peso)+'</td></tr>';});h+='</table>';}
 h+='<p class="rxn">dai transcript locali, 0 token &middot; peso = input + 1,25 &times; scritti in cache + 0,1 &times; letti + 5 &times; output</p>';
 c.innerHTML=h;
}
document.addEventListener("click",e=>{const b=e.target.closest(".rxb");if(!b)return;e.preventDefault();e.stopPropagation();
 cur={t:b.dataset.t,s:JSON.parse(b.dataset.s),f:JSON.parse(b.dataset.f)};document.getElementById("rxf").checked=false;rx.classList.add("on");carica();},true);
document.getElementById("rxx").onclick=()=>rx.classList.remove("on");
document.addEventListener("keydown",e=>{if(e.key==="Escape")rx.classList.remove("on");});
document.getElementById("rxf").onchange=carica;document.getElementById("rxp").onchange=carica;
})();
"""


def mt(x):
    """Token in forma breve: 1,2 M / 340 k."""
    return (f"{x / 1e6:.1f} M" if x >= 1e6 else f"{x / 1e3:.0f} k").replace(".", ",")


def pannello_agenti(qui=True):
    """Pannello del menu: subagenti per tipo negli ultimi 30 giorni (agenti.py, sola lettura). 07/12/2026."""
    import importlib  # agenti.py modificato dopo l'avvio del server: si ricarica
    mt_a = os.path.getmtime(agenti.__file__)
    if getattr(agenti, "_MT_CARICATO", None) != mt_a:
        importlib.reload(agenti)
    agenti._MT_CARICATO = mt_a
    try:
        st = agenti.statistiche()
    except Exception:
        st = None
    if not st:
        return '<p class="nota-c">statistiche dei subagenti in calcolo (circa 10 s): riapri il pannello tra poco</p>'
    rr = st["righe"]
    def riga(k, a, sotto=False):
        mod = max(a["mod"], key=a["mod"].get).replace("claude-", "")
        es = a["ok"] + a["ko"]
        ok = f'{100 * a["ok"] / es:.0f}%' if es else "n.d."
        nome = E(k[1]) if sotto else E(k[0])
        return (f'<tr class="{"gp" if sotto else ""}"><td>{"&nbsp;&nbsp;&#8627; " if sotto else ""}{nome}</td><td>{E(mod)}</td><td class="n">{a["n"]}</td>'
                f'<td class="n">{mt(a["inp"] / a["n"])}</td><td class="n">{mt(a["out"] / a["n"])}</td>'
                f'<td class="n">{a["dur"] / a["n"] / 60:.1f} min</td><td class="n">{ok}</td><td class="n">{a["ko"]}</td><td class="n">{a["nd"]}</td>'
                f'<td class="n">{a.get("rif", 0)}</td><td>{E(str(a.get("qwen", "")))}</td></tr>').replace(".", ",", 0)
    tipi = sorted((k for k in rr if not k[1]), key=lambda k: -rr[k]["n"])
    corpo = ""
    for k in tipi:
        corpo += riga(k, rr[k])
        if qui and k[0] == "general-purpose":  # parole delle descrizioni: solo su questo computer
            sott = sorted((x for x in rr if x[0] == "general-purpose" and x[1]), key=lambda x: -rr[x]["n"])
            corpo += "".join(riga(x, rr[x], True) for x in sott[:15])
    ora = datetime.fromtimestamp(st["ora"]).strftime("%H:%M")
    return ('<h3 style="margin:6px 0">Subagenti per tipo, ultimi 30 giorni <span class="nota">calcolato alle ' + ora + ', si ricalcola ogni 10 min</span></h3>'
            '<table class="cons"><tr><th>Tipo</th><th>Modello più usato</th><th>Lanci</th><th>Token in medi</th><th>Token out medi</th><th>Durata media</th>'
            '<th>Finiti ok</th><th>Errori</th><th>Esito n.d.</th><th>Rifatti (stima)</th><th>Modello locale? (suggerimento)</th></tr>' + corpo + '</table>'
            '<p class="nota-c">Token in = input + cache scritta + cache letta. Finiti ok = esito "completed" letto nella sessione madre '
            '(risposta dello strumento Agent o notifica di fine), in percentuale sugli esiti noti; esito n.d. = interrotto, in corso o non registrato. '
            'Per i general-purpose, le righe &#8627; li dividono per le prime due parole della descrizione del compito. '
            'Rifatti (stima) = nella stessa sessione, entro 30 min dalla fine, parte un altro subagente dello stesso tipo con la stessa descrizione o con parole come rifai, ripeti, correggi. '
            'Modello locale? = suggerimento con regola fissa (almeno 5 lanci, nessun errore, rifatti fino al 10%, uscita media sotto 15 k token, compito di estrazione, conteggio o smistamento, non di giudizio o scrittura): '
            '"da provare" si conferma solo con una prova affiancata sullo stesso compito.</p>')


def consumi(righe, pers):
    """Peso di oggi per sessione e per famiglia (sessione + figlie + nipoti); pannello riepilogativo."""
    cs = pers.get("_consumi")
    if cs is None:
        return '<p class="nota-c">consumi in calcolo: ricarica tra poco</p>'
    usati = set()
    for r in righe:
        r["tok"] = sum(cs[c]["peso"] for c in r.get("cli", []) if c in cs)
        usati.update(c for c in r.get("cli", []) if c in cs)
    per_id = {r["id"]: r for r in righe}
    figli = {}
    for r in righe:
        if r.get("madre") in per_id and r["madre"] != r["id"]:
            figli.setdefault(r["madre"], []).append(r)
    def fam(r, vis):
        if r["id"] in vis:
            return 0
        vis.add(r["id"])
        return r["tok"] + sum(fam(f, vis) for f in figli.get(r["id"], []))
    for r in righe:
        r["tok_fam"] = fam(r, set())
    def disc(r, vis):
        if r["id"] in vis:
            return []
        vis.add(r["id"])
        return [{"t": r["titolo"][:80], "cli": r.get("cli", [])}] + [x for f in figli.get(r["id"], []) for x in disc(f, vis)]
    for r in righe:
        r["rx_s"] = [{"t": r["titolo"][:80], "cli": r.get("cli", [])}]
        r["rx_f"] = disc(r, set())
    tot = sum(v["peso"] for v in cs.values())
    altre = sum(v["peso"] for k, v in cs.items() if k not in usati)
    att = sorted((r for r in {r["id"]: r for r in righe}.values() if r["tok"]), key=lambda r: -r["tok"])
    aree = {}
    for r in att:
        g = "Non assegnate" if r["comm"] == "Recenti" else r["comm"]
        aree[g] = aree.get(g, 0) + r["tok"]
    righe_s = "".join(f'<tr class="{"" if i < 10 else "oltre"}"><td>{i + 1}</td><td><button class="tok rxb" data-t="{E(r["titolo"], quote=True)}" data-s="{E(json.dumps(r.get("rx_s", [])), quote=True)}" data-f="{E(json.dumps(r.get("rx_f", [])), quote=True)}" title="radiografia: cosa ha consumato questa sessione">{E(r["titolo"][:60])} &#128300;</button></td><td>{E("Non assegnate" if r["comm"] == "Recenti" else r["comm"])}</td><td class="n">{mt(r["tok"])}</td>'
                      f'<td class="n">{mt(r["tok_fam"]) if r["tok_fam"] > r["tok"] else ""}</td><td class="n">{100 * r["tok"] / tot:.0f}%</td></tr>' for i, r in enumerate(att))
    righe_a = "".join(f'<tr><td>{E(a)}</td><td class="n">{mt(v)}</td><td class="n">{100 * v / tot:.0f}%</td></tr>' for a, v in sorted(aree.items(), key=lambda kv: -kv[1]))
    oc = min(float(pers.get("_ore_c") or 24), 720)
    per = f"{oc / 24:g} giorni" if oc >= 48 and oc % 24 == 0 else f"{oc:g} ore"
    per += " (massimo 30 giorni)" if float(pers.get("_ore_c") or 0) > 720 else ""
    return (f'<p><b>Ultime {per}: {mt(tot)}</b> token equivalenti &middot; {len(att)} sessioni del cruscotto'
            f'{f" &middot; {mt(altre)} da sessioni non nel cruscotto (terminale o archiviate)" if altre else ""}</p>'
            '<p class="nota-c">peso = input + 1,25 &times; scritti in cache + 0,1 &times; letti dalla cache + 5 &times; output: stima del costo relativo, dai transcript locali</p>'
            f'<table class="cons"><tr><th colspan="3">per gruppo</th></tr>{righe_a}</table>'
            f'<table class="cons"><tr><th>#</th><th>sessione</th><th>gruppo</th><th>periodo</th><th>con figlie</th><th>quota</th></tr>{righe_s}</table>'
            + ('<button id="tutte-c">mostra tutte</button>' if len(att) > 10 else ""))


# pannello audio: c'è solo dove è installato audio.py (non fa parte del pacchetto pubblico)
AUDIO_LINK = ('<a href="/audio" style="color:inherit">&#9835; audio</a> '
              if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio.py")) else "")
# pannello Anello: c'è solo dove è installato anello.py
if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "anello.py")):
    AUDIO_LINK += '<a href="/anello" style="color:inherit">&#9711; anello</a> '
# pagina Saggi (14/12/2026): fuori dalla pagina principale, si apre dal menu
if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "saggi.py")):
    AUDIO_LINK += '<a href="/saggi.html" style="color:inherit">&#9878; saggi<b id="mnuovi"></b></a> '
# manualetto delle skill (15/12/2026, in prova): per toglierlo basta spostare la cartella manuale/
if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manuale", "manuale.html")):
    AUDIO_LINK += '<a href="/manuale.html" style="color:inherit">&#9776; manuale</a> '


AG_JS = r"""
(function(){/* subagenti: elenco al clic sul segno, contatore e filtro in barra (07/12/2026) */
const p=document.createElement("div");p.id="agp";document.body.appendChild(p);
const es=x=>String(x).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const k=x=>x>=1e6?(x/1e6).toFixed(1).replace(".",",")+" M":Math.round(x/1e3)+" k";
const du=s=>s<60?s+" s":s<3600?Math.round(s/60)+" min":(s/3600).toFixed(1).replace(".",",")+" h";
document.addEventListener("click",e=>{const b=e.target.closest(".agb");
 if(!b){if(!p.contains(e.target))p.style.display="none";return;}
 e.preventDefault();e.stopPropagation();const a=JSON.parse(b.dataset.a);
 p.innerHTML="<b>Subagenti, ultime 24 ore</b><table><tr><th>Tipo</th><th>Modello</th><th>Cosa fa</th><th>Stato</th><th>Durata</th><th>Token in</th><th>Token out</th></tr>"+
 a.map(x=>"<tr><td>"+es(x.t)+(x.w==="background"?" (bg)":"")+"</td><td>"+es(x.m)+"</td><td>"+es(x.c)+"</td><td>"+(x.l?"al lavoro":"fermo")+"</td><td class=n>"+du(x.d)+"</td><td class=n>"+k(x.i)+"</td><td class=n>"+k(x.o)+"</td></tr>").join("")+
 "</table><div>token in = input + cache scritta + cache letta &middot; Esc o clic fuori per chiudere</div>";
 const r=b.getBoundingClientRect();p.style.display="block";p.style.maxWidth=(innerWidth-16)+"px";
 p.style.left=Math.max(8,Math.min(r.left,innerWidth-p.offsetWidth-8))+"px";p.style.top=Math.min(r.bottom+6,innerHeight-p.offsetHeight-8)+"px";},true);
document.addEventListener("keydown",e=>{if(e.key==="Escape")p.style.display="none";});
const vis={};document.querySelectorAll("details.t[data-ag]").forEach(d=>{vis[d.dataset.k]=+d.dataset.ag;});
const n=Object.values(vis).reduce((s,x)=>s+x,0),sp=document.getElementById("agn");if(sp)sp.textContent=n;
const f=document.getElementById("agf");if(f){let on=false;try{on=sessionStorage.getItem("soloag")==="1";}catch(_){}
 const ap=()=>{document.body.classList.toggle("soloag",on);f.classList.toggle("on",on);};ap();
 f.onclick=()=>{on=!on;try{sessionStorage.setItem("soloag",on?"1":"0");}catch(_){}ap();};}
})();
"""


# pannello Modelli: c'è solo dove è installato modelli.py (non fa parte del pacchetto pubblico)
MODELLI = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelli.py"))

AVVISO_JS = r"""
(function(){const s=document.getElementById("mnuovi");if(s)fetch("/modelli.json").then(r=>r.ok?r.json():null).then(d=>{
 if(d&&d.nuovi.length){s.textContent=" \u25cf "+(d.nuovi.length>1?d.nuovi.length+" modelli nuovi":"modello nuovo");s.title=d.nuovi.map(n=>n.modello).join(", ");}}).catch(()=>{});})();
"""


SAGGI_JS = r"""
(function(){
const box=document.createElement("section");box.id="saggi";
box.innerHTML='<h2 style="font-size:14px;margin:18px 0 6px">Saggi <span class="nota" id="saggi-ora"></span></h2><table id="saggi-t" style="border-collapse:collapse;font-size:13px;width:100%;max-width:980px"></table>';
document.body.appendChild(box);
const hd=document.createElement("span");hd.id="saggi-h";hd.style.cssText="cursor:pointer;font-size:12px;opacity:.85";hd.title="pannello Saggi in fondo alla pagina";hd.onclick=()=>box.scrollIntoView({behavior:"smooth"});
const hdr=document.querySelector("header");if(hdr)hdr.appendChild(hd);
const dur=s=>s<60?s+" s":s<3600?Math.round(s/60)+" min":Math.floor(s/3600)+" h "+String(Math.round(s%3600/60)).padStart(2,"0")+" min";
const num=n=>n>=1e6?(n/1e6).toFixed(1).replace(".",",")+" M":n>=1e3?Math.round(n/1e3)+" k":String(n);
const ora=t=>t?new Date(t*1000).toLocaleTimeString("it-IT",{hour:"2-digit",minute:"2-digit"}):"n.d.";
const esc=x=>String(x).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function carica(){fetch("/saggi").then(r=>r.json()).then(d=>{
 const t=document.getElementById("saggi-t");if(d.errore){t.innerHTML="<tr><td>"+esc(d.errore)+"</td></tr>";return;}
 document.getElementById("saggi-ora").textContent="aggiornato alle "+d.ora+" · si aggiorna ogni 30 s";
 const td='style="padding:4px 10px;border-bottom:1px solid rgba(128,128,128,.35);vertical-align:middle"';
 let h='<tr><th '+td+' align="left">saggio</th><th '+td+' align="left">adesso</th><th '+td+' align="right">fatte oggi</th><th '+td+' align="left">consumo oggi</th><th '+td+' align="left">ultima attività</th></tr>';
 d.saggi.forEach(r=>{const a=r.adesso;
  const stato=a?a.lanci.map(l=>'<b>al lavoro</b> da '+dur(l.da)+' · '+esc(l.cosa||'al lavoro')+' · '+esc(l.modello||'n.d.')+' · livello '+esc(l.livello||'n.d.')+' <button class="ferma" data-pid="'+l.pid+'" data-nome="'+esc(r.nome)+'" title="ferma questo lancio (chiede conferma)">ferma</button>').join('<br>'):'fermo';
  const pc=Math.min(100,Math.round(100*r.consumo/(r.massimo||1)));
  const barra='<span title="rispetto al giorno più pesante degli ultimi 14" style="display:inline-block;width:120px;height:8px;border:1px solid rgba(128,128,128,.6);vertical-align:middle;margin-right:6px"><span style="display:block;height:100%;width:'+pc+'%;background:currentColor;opacity:.55"></span></span>';
  h+='<tr><td '+td+'>'+esc(r.nome)+' <span class="nota">'+esc(r.modello)+'</span></td><td '+td+'>'+stato+'</td><td '+td+' align="right" title="fasi dei giri saggi chiuse oggi + altre sessioni di oggi">'+r.fatte+(r.altre?' <span class="nota">+ '+r.altre+' altre</span>':'')+'</td><td '+td+'>'+barra+num(r.consumo)+' '+esc(r.unita)+'</td><td '+td+'>'+ora(r.ultimo)+'</td></tr>';});
 t.innerHTML=h;
 hd.innerHTML="Saggi: "+d.saggi.map(r=>esc(r.nome)+" "+(r.adesso?"<b>al lavoro</b> "+dur(r.adesso.da)+(r.adesso.n>1?" (x"+r.adesso.n+")":""):"fermo")).join(" · ");
 t.querySelectorAll("button.ferma").forEach(x=>x.onclick=()=>{if(!confirm("Fermare il lancio di "+x.dataset.nome+" (processo "+x.dataset.pid+")? La fase del giro dei saggi andrà rifatta."))return;
  fetch("/saggi/ferma?pid="+x.dataset.pid,{headers:{"X-Cruscotto":"1"}}).then(r=>r.text()).then(m=>{alert(m);carica();});});}).catch(()=>{});}
carica();setInterval(carica,30000);})();
"""


MODELLI_JS = r"""
(function(){/* pannello Modelli (15/12/2026): scelte in modelli.json, valgono dal lancio successivo */
const b=document.createElement("section");b.id="modelli";document.body.appendChild(b);
const esc=x=>String(x??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const td='style="padding:4px 10px;border-bottom:1px solid rgba(128,128,128,.35);text-align:left"';
const gg=t=>t?esc(t.slice(8,10)+"/"+t.slice(5,7)+"/"+t.slice(0,4)+" "+t.slice(11,16)):"mai";
const inv=(p,d)=>fetch(p,{method:"POST",headers:{"X-Cruscotto":"1","Content-Type":"application/json"},body:JSON.stringify(d)}).then(async r=>{if(!r.ok)alert(await r.text());carica();}).catch(()=>alert("il cruscotto non risponde"));
const sel=(c,v,l)=>'<select class="'+c+'">'+l.map(x=>'<option'+(x===v?' selected':'')+'>'+esc(x)+'</option>').join("")+'</select>';
function carica(){fetch("/modelli.json").then(r=>{if(!r.ok)throw 0;return r.json();}).then(d=>{
 let h='<h2 style="font-size:14px;margin:24px 0 6px">Modelli</h2>';
 if(d.errore)h+='<p><b>modelli.json non valido:</b> '+esc(d.errore)+'. Le scelte sono bloccate.</p>';
 d.nuovi.forEach((n,i)=>{h+='<p><b>Modello nuovo: '+esc(n.modello)+'</b> '+(n.collaudo?'collaudato ('+esc(n.collaudo)+'), si può scegliere':'da collaudare, non ancora selezionabile')+' <button class="ign" data-i="'+i+'">ignora</button></p>';});
 h+='<table style="border-collapse:collapse;font-size:13px;width:100%"><tr><th '+td+'>agente</th><th '+td+'>modello</th><th '+td+'>impegno</th><th '+td+'></th><th '+td+'>stato</th></tr>';
 d.ruoli.forEach((r,i)=>{h+='<tr data-i="'+i+'"><td '+td+'>'+esc(r.nome)+'</td><td '+td+'>'+sel("m",r.modello,r.modelli)+'</td><td '+td+'>'+sel("e",r.impegno,r.impegni)+'</td><td '+td+'><button class="app" disabled>applica</button></td><td '+td+'>'+
  (r.collegato?'vale dal prossimo lancio':'<b>scelta solo annotata</b>: la skill usa ancora '+esc(r.in_uso.join(" / ")))+(r.il?' <span class="nota">scelto il '+gg(r.il)+'</span>':'')+
  (r.ultimo?'<br><span class="nota">ultimo lancio '+gg(r.ultimo.ora)+': '+esc(r.ultimo.modello)+' / '+esc(r.ultimo.impegno)+'</span>':'')+'</td></tr>';});
 h+='</table><h2 style="font-size:14px;margin:18px 0 6px">Altri agenti <span class="nota">sola lettura</span></h2><table style="border-collapse:collapse;font-size:13px;width:100%">';
 d.lettura.forEach(r=>{h+='<tr><td '+td+'>'+esc(r.nome)+'</td><td '+td+'>'+esc(r.modello)+'</td><td '+td+'>'+esc(r.impegno)+'</td><td '+td+' class="nota">'+esc(r.dove)+'</td></tr>';});
 h+='</table><p class="nota">Ultimo controllo dei modelli nuovi: '+gg(d.controllo)+Object.entries(d.fonti).map(([f,x])=>x.errore?' &middot; '+esc(f)+' non letto: '+esc(x.errore):'').join("")+' <button id="mctl">controlla adesso</button></p>';
 b.innerHTML=h;
 b.querySelectorAll("tr[data-i]").forEach(t=>{const r=d.ruoli[t.dataset.i],m=t.querySelector(".m"),e=t.querySelector(".e"),a=t.querySelector(".app");
  m.onchange=e.onchange=()=>{a.disabled=!!d.errore||(m.value===r.modello&&e.value===r.impegno);};
  a.onclick=()=>{a.disabled=true;inv("/modelli/imposta",{ruolo:r.id,modello:m.value,impegno:e.value,rev:d.rev});};});
 b.querySelectorAll(".ign").forEach(x=>x.onclick=()=>inv("/modelli/ignora",d.nuovi[x.dataset.i]));
 document.getElementById("mctl").onclick=e=>{e.target.disabled=true;e.target.textContent="controllo…";inv("/modelli/controlla",{});};
 }).catch(()=>{b.innerHTML='<h2 style="font-size:14px;margin:24px 0 6px">Modelli</h2><p>Pannello non disponibile: il servizio del cruscotto va riavviato.</p>';});}
carica();})();
"""


def pagina_saggi():
    """Pagina a sé dei Saggi: stato in tempo reale, consumi, lanci da fermare. Sotto, il pannello Modelli."""
    return ('<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Saggi | Cruscotto Daily</title><style>:root{color-scheme:light dark}body{font:14px -apple-system,system-ui,sans-serif;margin:0 auto;padding:16px 20px;max-width:1100px;'
            'background:#16150f;color:#e8e6df}@media (prefers-color-scheme:light){body{background:#fafaf7;color:#1c1b17}}a{color:inherit}.nota{opacity:.7;font-size:12px}'
            'button{font:inherit;font-size:12px;cursor:pointer}h1{font-size:18px;margin:4px 0 10px}</style></head><body>'
            '<p><a href="/">&larr; cruscotto</a></p><h1>Saggi</h1><p class="nota" id="saggi-h"></p>'
            '<script>' + SAGGI_JS.replace('document.querySelector("header")', 'null').replace('box.scrollIntoView({behavior:"smooth"})', '0') + '</script>' + ('<script>' + MODELLI_JS + '</script>' if MODELLI else '') + '</body></html>')


def js_sicuro(x):
    """JSON da mettere dentro <script>: "<" diventa \\u003c, così un "</script>" nei dati non chiude lo script."""
    return json.dumps(x, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


# interruttore verso la vista Standard (standard.py, bloccata): qui va tutto il nuovo
VISTA_SW = ('<div style="display:flex;justify-content:flex-end;padding:10px 0 2px;font:13px system-ui,sans-serif">'
            '<a href="/vista?v=std" style="padding:7px 12px;border:1px solid var(--bd);border-right:0;border-radius:8px 0 0 8px;color:var(--tx2);text-decoration:none">Standard</a>'
            '<span style="padding:7px 12px;border-radius:0 8px 8px 0;background:#e8b04b;color:#1c1b19;font-weight:600">Sviluppatore</span></div>')


def pagina(righe, ore, ordine=None, live=False, fatti=None, fissate=(), calde=12, pers=None):
    ordine, fatti, pers = ordine or {}, fatti or {}, pers or {}
    pers["_ore_c"] = ore
    pann_c = consumi(righe, pers)
    nomi_p = pers.get("nomi") or {}
    note_p = pers.get("note") or {}
    try:  # sessioni al lavoro adesso (hook di Claude Code, stessa fonte del deck): bordo che pulsa
        _st = json.load(open(os.path.expanduser("~/claude-status-led/state.json"), encoding="utf-8"))
        _lav = {k for k, v in _st.items() if isinstance(v, dict) and v.get("s") == "Y" and time.time() - float(v.get("t") or 0) < 3 * 3600}
    except Exception:
        _lav = set()
    for r in righe:
        r["lav"] = any(c in _lav for c in r.get("cli") or [])
    for r in righe:  # "fatto" vale finché la sessione non riprende a lavorare
        r["fatto"] = r["id"] in fatti and int(r["ult"]) <= _num(fatti[r["id"]])  # interi come data-u del pulsante
        if r["fatto"]:
            r["attesa"] = r["guarda"] = False
        r["fissa"] = r["id"] in fissate
    ora0 = time.time() * 1000
    tutte = righe
    scelta = pers.get("criterio") == "scelta"
    nasc = 0
    if scelta:  # vista "scelta mia": solo le sessioni spuntate, qualunque sia il periodo
        sc = set(pers.get("scelte") or [])
        nasc = sum(1 for r in tutte if r["id"] not in sc and r["attesa"])
        tutte = [r for r in tutte if r["id"] in sc]
        righe = list(tutte)
    else:
        righe = [r for r in tutte if r["fissa"] or r["ult"] >= ora0 - ore * 3600 * 1000]
    massimo = max([r["turni"] for r in tutte] or [1])
    # aree: quelle automatiche più quelle create a mano (chiave "m_...")
    aree = list(AREE) + [(str(x.get("k")), str(x.get("nome") or x.get("k"))) for x in (pers.get("aree") or [])
                         if isinstance(x, dict) and str(x.get("k", "")).startswith("m_")]
    note = {r["id"]: note_p.get(r["id"], "") for r in righe}
    if pers.get("criterio") == "cartelle":  # un'area per disco o cartella principale
        dd = sorted({radice(r["cwd"]) for r in tutte}, key=str.lower)
        aree = [(chiave_gruppo("d:" + d), d) for d in dd] + [a for a in AREE if a[0] != "altro" and any(r["area"] == a[0] for r in tutte)] + [a for a in aree if a[0].startswith("m_")] + [("altro", "Non assegnate")]
    else:  # gruppi di Code presenti, poi le aree a mano, in fondo le non assegnate
        gg = sorted({r["gruppo"] for r in tutte if r["gruppo"]}, key=str.lower)
        aree = [(chiave_gruppo(g), g) for g in gg] + [a for a in aree if a[0].startswith("m_")] + [("altro", "Non assegnate")]
    chiavi = {k for k, _ in aree}
    for r in righe:  # spostata in un'area che non esiste più: torna in "Altre cartelle"
        if r["area"] not in chiavi:
            r["area"] = "altro"
    blocchi, nav = [], []
    # aree di Codex alla pari con quelle di Claude Code (20/12/2026): ogni titolo dice da dove viene; solo da questo Mac
    ar_cx = []  # le aree di Codex restano nella versione per questo Mac
    di_cc = ' <span class="orig">- Claude Code</span>' if ar_cx else ""
    for a, nome in in_ordine(aree, lambda x: x[0], ordine.get("aree")):
        nome = nomi_p.get("a:" + a) or nome
        ra = [r for r in righe if r["area"] == a]
        if not ra and not a.startswith("m_"):
            continue
        att = sum(r["attesa"] for r in ra)
        ea = E(a, quote=True)
        segno = f' <i title="aspettano te">&#9203; {att}</i>' if att else ""
        nav.append(f'<a class="a-cc" href="#{ea}">{E(nome)}{di_cc} <b>{len(ra)}</b>{segno}</a>')
        comm = {}
        for r in ra:
            comm.setdefault(r["comm"], []).append(r)
        ordinate = sorted(comm.items(), key=lambda kv: (-sum(x["attesa"] for x in kv[1]), -max(x["ult"] for x in kv[1])))
        ordinate = in_ordine(ordinate, lambda kv: kv[0], ordine.get("comm", {}).get(a))
        corpo = ""
        for c, rr in ordinate:
            rr.sort(key=lambda r: (r["fatto"], not r["attesa"], -r["ult"]))
            rr = in_ordine(rr, lambda r: r["id"], ordine.get("tess", {}).get(c))
            n = sum(r["attesa"] for r in rr)
            ec = E(c, quote=True)
            nc = nomi_p.get("c:" + c) or c
            notac = note_p.get("c:" + c, "")
            solo = " solo" if len(ordinate) == 1 and c in (nome, "Recenti") else ""
            corpo += (f'<div class="comm{solo}" draggable="true" data-k="{ec}"><h3><span class="fr">&#9662;</span><span class="tit" data-chiave="c:{ec}">{E(nc)}</span>'
                      f'<button class="ed live" data-chiave="c:{ec}" title="rinomina">&#9998;</button><button class="ed live" data-nota="c:{ec}" data-v="{E(notac, quote=True)}" title="nota">&#128221;</button>'
                      f'<span>{len(rr)} sessioni{f" &middot; {n} aspettano te" if n else ""}</span></h3>'
                      + (f'<p class="nota-c">{E(notac)}</p>' if notac else "")
                      + f'<div class="g">{albero(rr, massimo, pers)}</div></div>')
        if not corpo:
            corpo = '<p class="nota-c">area vuota: trascina qui una commessa o una sessione</p><div class="g vuota"></div>'
        # pulsante a parte: le f-string annidate con lo stesso apice non si leggono prima di Python 3.12
        btn_el = (f'<button class="tarea live" data-k="{ea}" title="elimina quest&#39;area: le sessioni spostate qui tornano al loro gruppo">&#10005; elimina area</button>'
                  if a.startswith("m_") else "")
        blocchi.append(f'<section class="a-cc" id="{ea}" data-k="{ea}"><h2 draggable="true"><span class="fr">&#9662;</span><span class="tit" data-chiave="a:{ea}">{E(nome)}</span>{di_cc}{btn_el}'
                       f'<button class="ed live" data-chiave="a:{ea}" title="rinomina">&#9998;</button></h2>{corpo}</section>')
    for k, nome, n, att, g in ar_cx:
        di_cx = ' <span class="orig ox">- Codex</span>'
        segno = f' <i title="aspettano te">&#9203; {att}</i>' if att else ""
        nav.append(f'<a class="a-cx" href="#{k}">{E(nome)}{di_cx} <b>{n}</b>{segno}</a>')
        blocchi.append(f'<section class="a-cx" id="{k}" data-k="{k}"><h2><span class="fr">&#9662;</span><span>{E(nome)}</span>{di_cx}</h2>'
                       f'<div class="comm solo" data-k="{k}"><h3><span class="fr">&#9662;</span><span>{E(nome)}</span><span>{n} sessioni</span></h3><div class="g">{g}</div></div></section>')
    # fascia WORKING: fissate (sempre) + sessioni con attività nelle ultime `calde` ore; restano anche nel loro gruppo
    ora_ms = time.time() * 1000
    # chi aspetta te c'è sempre, anche se fermo da più di `calde` ore (12/12/2026: restava solo nella sua area)
    hot = [r for r in tutte if r["attesa"] or r["fissa"] or r["ult"] >= ora_ms - calde * 3600 * 1000]
    vecchie = (pers or {}).get("ordine_vista") == "u+"
    hot.sort(key=lambda r: (not r["attesa"], r["ult"] if (r["attesa"] and vecchie) else -r["ult"]))  # prima chi aspetta te, la più recente in alto (come il deck)
    # chi aspetta te sta in cima una per una, fuori dalle famiglie: una figlia in attesa non resta sotto una madre che non aspetta
    hot_att, hot_resto = [r for r in hot if r["attesa"]], [r for r in hot if not r["attesa"]]
    cmd = ""
    if live:
        per = [(6, "6 ore"), (12, "12 ore"), (24, "24 ore"), (48, "48 ore"), (72, "3 giorni"), (168, "1 settimana")]
        cmd = ('<span class="cmd-ic"><select id="calde" title="da quanto tempo: vale per questa fascia">'
               + "".join(f'<option value="{v}"{" selected" if v == calde else ""}>{t}</option>' for v, t in per) + "</select></span>")
    if hot or cmd:
        blocchi.insert(0, f'<section class="hot" id="working" data-k="working"><h2><span class="fr">&#9662;</span> In corso <span class="nota">chi aspetta te in alto, poi le fissate &#128204; e le attive nelle ultime {calde:g} ore &middot; {len(hot)}</span>{cmd}</h2>'
                          f'<div class="g">{"".join(tessera(r, massimo, pers) for r in hot_att)}{albero(hot_resto, massimo, pers)}</div></section>')
    sel = [r for r in tutte if r["id"] in set(pers.get("scelte") or [])] if not scelta else []
    if sel:
        sel.sort(key=lambda r: -r["ult"])
        blocchi.insert(0, f'<section class="hot" id="selezione" data-k="selezione"><h2><span class="fr">&#9662;</span> La mia selezione <span class="nota">{len(sel)} &middot; restano anche nel loro gruppo</span></h2>'
                          f'<div class="g">{albero(sel, massimo, pers)}</div></section>')
    if scelta:
        avv = (f'<p class="avv-sc">{nasc} {"sessione non scelta ti aspetta" if nasc == 1 else "sessioni non scelte ti aspettano"}: le vedi togliendo "solo selezione"</p>' if nasc else "")
        if not tutte:
            avv += '<p class="avv-sc">nessuna sessione scelta: opzioni &rarr; &#9745; scegli sessioni</p>'
        blocchi.insert(0, avv)
    gen = datetime.now().strftime("%d/%m/%Y %H:%M")
    tot = len(hot_att)  # quante ne mostra il filtro "aspettano te": le stesse di "In corso"
    return f'''<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Cruscotto Daily {gen}</title>
<style>{RX_CSS}
:root{{--bg:#1c1b19;--pan:#262522;--bd:#3a3834;--tx:#ece9e3;--tx2:#a8a39a;--acc:#d97757}}
html[data-tema=chiaro]{{--bg:#f6f4f0;--pan:#ffffff;--bd:#d9d5ce;--tx:#1f1d1a;--tx2:#6b665e;--acc:#b8532f}}
html[data-tema=chiaro] .ta.risp{{color:color-mix(in srgb,var(--cg) 45%,black)}} html[data-tema=chiaro] .ta.appr{{color:color-mix(in srgb,var(--cv) 45%,black)}} html[data-tema=chiaro] .seg,html[data-tema=chiaro] .sgx{{color:color-mix(in srgb,var(--ca) 50%,black)}}
@media (prefers-color-scheme:light){{html[data-tema=sistema] .ta.risp{{color:color-mix(in srgb,var(--cg) 45%,black)}} html[data-tema=sistema] .ta.appr{{color:color-mix(in srgb,var(--cv) 45%,black)}} html[data-tema=sistema] .seg,html[data-tema=sistema] .sgx{{color:color-mix(in srgb,var(--ca) 50%,black)}}}}
@media (prefers-color-scheme:light){{html[data-tema=sistema]{{--bg:#f6f4f0;--pan:#ffffff;--bd:#d9d5ce;--tx:#1f1d1a;--tx2:#6b665e;--acc:#b8532f}}}}
.tema button{{padding:5px 9px}} .tema button.on{{color:var(--tx);border-color:var(--acc)}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 "DM Sans",system-ui,sans-serif;padding:0 32px 48px}}
.mono,header,nav,h2,.m,.q{{font-family:"SF Mono","DM Mono",Menlo,monospace}}
header{{display:flex;flex-wrap:wrap;gap:8px 28px;align-items:baseline;padding:20px 0 10px;border-bottom:1px solid var(--bd)}} html,body{{overflow-x:hidden;max-width:100%}} nav>*{{flex-wrap:wrap}}
header h1{{font-size:18px;margin:0;color:var(--acc);font-weight:600}} header span{{color:var(--tx2);font-size:13px}}
.k{{font-size:26px;color:var(--tx);font-weight:600}} .k.a{{color:#e8b04b}}
nav{{position:sticky;top:0;background:var(--bg);padding:10px 0;z-index:2;display:flex;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--bd)}}
nav a,nav button{{color:var(--tx2);text-decoration:none;font:inherit;font-size:13px;border:1px solid var(--bd);border-radius:6px;padding:5px 10px;background:var(--pan);cursor:pointer}}
nav button#agg{{background:#1f6feb;color:#fff;border-color:#1f6feb;font-weight:600}} nav button.aperto{{background:#9fd3f5;color:#0b2a40;border-color:#5fb3e8}} 
nav a:hover,nav button.on{{color:var(--tx);border-color:var(--acc)}} nav b{{color:var(--tx)}} nav i{{color:#e8b04b;font-style:normal}}
h2{{font-size:20px;font-weight:600;margin:36px 0 4px;letter-spacing:.02em}} .pr{{color:var(--acc)}}
.comm h3{{font-size:26px;font-weight:600;margin:22px 0 10px;letter-spacing:-.01em}}
.comm h3 span{{font-size:13px;font-weight:400;color:var(--tx2);margin-left:12px}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}}
.t{{background:var(--pan);border:1px solid var(--bd);border-left:4px solid var(--c);border-radius:8px}}
.t.attesa{{border-color:#5a4a2a;border-left-color:var(--c)}}
.t summary{{list-style:none;cursor:pointer;padding:14px 14px 12px}} .t summary::-webkit-details-marker{{display:none}}
.t:hover{{border-color:var(--c)}}
.top{{display:flex;justify-content:space-between;align-items:flex-start}}
.t svg{{width:38px;height:38px;fill:none;stroke:var(--c);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}}
.q{{font-size:15px;font-weight:600;color:var(--tx2);letter-spacing:0;white-space:nowrap}}
.t h4{{font-size:19px;font-weight:600;margin:8px 0 0;line-height:1.2}}
.sub{{margin:2px 0 6px;color:var(--tx2);font-size:13px}}
.serve{{margin:6px 0;font-size:13px;color:#e8b04b}}
.m{{font-size:11px;color:var(--tx2)}}
.d{{padding:10px 14px 14px;border-top:1px solid var(--bd);font-size:13px;color:var(--tx)}}
.btn{{display:inline-block;margin-top:4px;color:var(--bg);background:var(--acc);text-decoration:none;padding:5px 12px;border-radius:6px;font-size:13px;font-weight:600}} .btn2{{display:inline-block;margin:4px 0 0 6px;color:#7fb8e6;border:1px solid #7fb8e6;text-decoration:none;padding:3px 8px;border-radius:6px;font-size:11px}} .btn2:hover{{background:color-mix(in srgb,#7fb8e6 15%,transparent)}}
.t.fatto{{opacity:.45;border-left-color:#555}} .t.fatto svg{{stroke:#777}}
.ok{{margin-left:6px;font:inherit;font-size:13px;background:transparent;color:var(--tx2);border:1px solid var(--bd);border-radius:6px;padding:4px 10px;cursor:pointer}} .ok:hover{{color:var(--tx);border-color:var(--tx2)}}
.hide{{display:none}} .vis button{{margin-right:2px;font-size:14px;padding:6px 14px}} .vis button.on{{background:var(--acc);color:var(--bg);border-color:var(--acc)}} .vis{{margin-right:10px}} .fin{{color:var(--tx2);font-size:13px;margin-right:10px}} .fin button{{padding:5px 9px}} #fn{{color:var(--tx);font-style:normal}}
body.v-min .g{{grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:4px}} .rest{{display:none}} body.v-min .rest{{display:inline}}
body.v-min .sub,body.v-min .serve,body.v-min .m,body.v-min .comm h3 span{{display:none}}
body.v-min .t summary{{padding:4px 8px;display:flex;align-items:center;gap:8px}} body.v-min .top{{display:contents}} body.v-min .t svg{{width:16px;height:16px;flex:none}} body.v-min .q{{font-size:11px;order:3;margin-left:auto;letter-spacing:0}} body.v-min .t{{border-radius:4px}}
body.v-min .t h4{{font-size:13px;font-weight:500;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}} body.v-min .comm h3{{font-size:17px;margin:14px 0 6px}} body.v-min h2{{margin-top:20px}} .drag{{opacity:.4}} [draggable]{{cursor:grab}} .comm h3,h2{{cursor:grab}}
@media (max-width:700px){{body{{padding:0 12px 32px}} .comm h3{{font-size:21px}} .g{{grid-template-columns:1fr 1fr}} header{{flex-wrap:wrap;gap:12px}}}}
@media (max-width:520px){{.g{{grid-template-columns:1fr}}}}
.hot{{border-bottom:1px solid var(--bd);padding-bottom:18px}} .hot h2{{color:var(--acc)}} .nota{{font-size:12px;color:var(--tx2);font-weight:400;margin-left:10px}}
.pin{{font-size:16px;margin-left:auto;margin-right:6px}} .fx{{margin-left:6px;font:inherit;font-size:13px;background:transparent;color:var(--tx2);border:1px solid var(--bd);border-radius:6px;padding:4px 10px;cursor:pointer}}
.dt{{display:none}} body.v-min .t summary{{display:grid;grid-template-columns:16px 1fr auto auto;grid-template-areas:"i t p q" "i d p q";column-gap:8px;row-gap:0}}
body.v-min .t svg{{grid-area:i}} body.v-min .t h4{{grid-area:t}} body.v-min .q{{grid-area:q}} body.v-min .pin{{grid-area:p;font-size:11px;margin:0}}
body.v-min .dt{{display:block;grid-area:d;font-size:10.5px;color:var(--tx2);opacity:.75;font-family:"SF Mono",Menlo,monospace}}
#ora{{color:var(--tx);font-size:13px}} #ora small{{display:block;color:var(--tx2);font-size:11px}}
.ord{{color:var(--tx2);font-size:13px;margin-right:10px}} .ord select{{font:inherit;background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:6px;padding:4px 6px}}
.aperta{{display:none}} .t.win .aperta{{display:inline}} .t svg.pc{{width:13px;height:13px;stroke:#5fd38d;stroke-width:2;vertical-align:-2px;margin-right:5px}}
.t.win{{box-shadow:inset 0 0 0 1px #2f5d43}}
.per select,.per input{{font:inherit;font-size:13px;background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:6px;padding:3px 6px}}
.leg{{color:var(--tx2);font-size:12px;margin-top:40px}} .bar{{display:inline-block;width:140px;height:6px;border-radius:3px;vertical-align:middle;background:linear-gradient(90deg,#5a8cc8,#d6a046,#d9573c)}}

.cache{{display:none;margin-left:auto;margin-right:6px;font-family:"SF Mono",Menlo,monospace;font-size:12px;font-weight:700;align-items:center;gap:4px;white-space:nowrap}}
html.tec .cache.on{{display:inline-flex}} .ctxp{{display:none;font:700 11px "SF Mono",Menlo,monospace;color:var(--c);margin-right:6px;white-space:nowrap}} html.tec .ctxp,.t.cpa .ctxp{{display:inline}} html:not(.tec) .t{{border-left-color:var(--bd)}} html:not(.tec) .fam>.t{{border-left-color:var(--acc)}} html:not(.tec) .t.cpa,html:not(.tec) .fam>.t.cpa{{border-left-color:var(--c)}} .cache svg.tri{{width:22px!important;height:22px!important;stroke-width:2!important}}
.cache.rosso{{color:#e5484d}} .cache.rosso svg.tri{{stroke:#e5484d!important;fill:rgba(229,72,77,.18)!important;animation:lamp 1s steps(2,start) infinite}}
.cache.giallo{{color:#e8b04b}} .cache.giallo svg.tri{{stroke:#e8b04b!important}}
.cache.grigio{{color:var(--tx2)}} .cache.grigio svg.tri{{stroke:var(--tx2)!important}}
@keyframes lamp{{to{{visibility:hidden}}}}
.t.cx-rosso{{border-color:#e5484d!important;box-shadow:0 0 0 1px #e5484d}}
body.v-min .cache{{grid-area:p;font-size:10px}} body.v-min .cache svg.tri{{width:14px!important;height:14px!important}}
.chiuso>:not(h2):not(h3){{display:none!important}} h2 .fr,h3 .fr{{display:inline-block;transition:transform .15s;color:var(--acc);margin-right:6px}} .chiuso>h2 .fr,.chiuso>h3 .fr{{transform:rotate(-90deg)}}
.ed{{font:inherit;font-size:12px;background:transparent;border:0;color:var(--tx2);cursor:pointer;opacity:0;margin-left:6px;padding:0 4px}} h2:hover .ed,h3:hover .ed{{opacity:1}}
[contenteditable=true]{{outline:1px dashed var(--acc);padding:0 4px;cursor:text}}
.nota-c{{font-size:13px;color:var(--tx2);margin:-6px 0 8px;font-style:italic}} .nota-t{{margin:4px 0;font-size:12.5px;color:var(--tx2);font-style:italic}}
.nt{{margin-left:6px;font:inherit;font-size:13px;background:transparent;color:var(--tx2);border:1px solid var(--bd);border-radius:6px;padding:4px 10px;cursor:pointer}}
.arch{{font-size:11px;color:var(--tx2);border:1px solid var(--bd);border-radius:4px;padding:0 4px;margin-left:6px}}
.su{{outline:2px dashed var(--acc);outline-offset:4px;border-radius:6px}}
#cerca{{font:inherit;font-size:13px;background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:6px;padding:4px 8px;width:150px}}
#nuova{{font-size:13px}} body.statico .live,body.statico .fin,body.statico #sopra,body.statico .ed,body.statico #nuova{{display:none!important}}
#avviso{{display:none;position:fixed;right:16px;bottom:16px;z-index:9;background:#3a1416;color:#ffd7d7;border:1px solid #e5484d;border-radius:8px;padding:10px 14px;font-size:13px;max-width:340px}}
#avviso.on{{display:block}}
.proposte{{border:2px solid #39ff14;box-shadow:0 0 12px 2px rgba(57,255,20,.6);border-radius:8px;padding:4px 8px}} .proposte h2{{color:#39ff14}} .prop{{border-left:4px solid #39ff14;margin:6px 0;padding:4px 8px}} .prop p{{margin:3px 0}} .prop small{{opacity:.7;display:block;word-break:break-all}} .pb button{{margin:4px 6px 0 0}}
.t.appr,.fam>.t.appr{{border:2px solid var(--cv)!important;box-shadow:0 0 6px 1px color-mix(in srgb,var(--cv) 45%,transparent)}} .t.risp,.fam>.t.risp{{border:2px solid var(--cg)!important;box-shadow:0 0 8px 1px color-mix(in srgb,var(--cg) 55%,transparent)}}
@keyframes plav{{0%,100%{{border-color:#5a6270;box-shadow:0 0 0 1px rgba(120,135,155,.25)}}50%{{border-color:#c9d6ea;box-shadow:0 0 14px 4px rgba(170,195,235,.9)}}}}html .t.lav{{position:relative}}html .t.lav::after{{content:"";position:absolute;inset:-4px;border:2px solid #d4e2f7;border-radius:10px;pointer-events:none;animation:plav2 1.3s ease-in-out infinite!important}}@keyframes plav2{{0%,100%{{opacity:.1}}50%{{opacity:1}}}}
@keyframes pv{{0%,100%{{box-shadow:0 0 3px 1px color-mix(in srgb,var(--cv) 30%,transparent)}}50%{{box-shadow:0 0 12px 3px color-mix(in srgb,var(--cv) 80%,transparent)}}}}@keyframes pg{{0%,100%{{box-shadow:0 0 3px 1px color-mix(in srgb,var(--cg) 30%,transparent)}}50%{{box-shadow:0 0 12px 3px color-mix(in srgb,var(--cg) 80%,transparent)}}}}@keyframes pa{{0%,100%{{opacity:1}}50%{{opacity:.35}}}}@keyframes pp{{0%,100%{{outline-color:var(--cp)}}50%{{outline-color:color-mix(in srgb,var(--cp) 35%,transparent)}}}}
html.bl-v .t.appr{{animation:pv 3s ease-in-out infinite}} html.bl-g .t.risp{{animation:pg 3s ease-in-out infinite}} html.bl-g:not(.bl-v) .t.doppio{{animation:pg 3s ease-in-out infinite}} html.bl-a .t.sc::after{{animation:pa 3s ease-in-out infinite}} html.bl-p .t.ev{{animation:pp 3s ease-in-out infinite}} html.bl-v.bl-p .t.appr.ev{{animation:pv 3s ease-in-out infinite,pp 3s ease-in-out infinite}} html.bl-g.bl-p .t.risp.ev{{animation:pg 3s ease-in-out infinite,pp 3s ease-in-out infinite}}
@media (prefers-reduced-motion:reduce){{html .t,html .t::after,.cache svg.tri{{animation:none!important}}}}
body.v-min .t summary>.da,body.v-min .t summary>.nota-t,body.v-min .t summary>.att,body.v-min .t summary>.seg{{grid-column:2/-1;grid-row:auto;margin:1px 0 0}}
.comm.solo>h3{{display:none}} #opzioni{{display:flex;flex-wrap:wrap;gap:8px 14px;width:100%;padding:8px 0;border-top:1px dashed var(--bd)}} #opzioni.hide{{display:none}} .agb{{margin-left:8px;font:inherit;font-size:11px;color:var(--tx2);background:none;border:1px solid var(--bd);border-radius:3px;padding:0 5px;cursor:pointer;white-space:nowrap}} #agp{{position:fixed;z-index:50;display:none;background:var(--pan);color:var(--tx);border:1px solid var(--bd);padding:8px 10px;font-size:12px;max-height:70vh;overflow:auto}} #agp table{{border-collapse:collapse}} #agp th,#agp td{{text-align:left;padding:2px 6px;border-bottom:1px solid var(--bd);font-weight:400}} #agp th{{font-weight:600}} #agp td.n{{text-align:right;white-space:nowrap}} body.soloag details.t[data-ag="0"]{{display:none}} #agf.on{{outline:1px solid currentColor}} .tok{{margin-left:8px;color:var(--tx2);font-size:11px;white-space:nowrap}} #pcons{{width:100%;font-size:13px;color:var(--tx2)}} #pcons.hide{{display:none}} #pagt{{width:100%;font-size:13px;color:var(--tx2)}} #pagt.hide{{display:none}} #pagt tr.gp td{{color:var(--tx2);font-size:12px}} #pcons b{{color:var(--tx)}} table.cons{{border-collapse:collapse;margin:6px 0 10px;width:100%;max-width:760px}} table.cons td,table.cons th{{border-bottom:1px solid var(--bd);padding:2px 6px;text-align:left;font-weight:400}} table.cons th{{color:var(--tx);font-weight:600}} table.cons td.n{{text-align:right;white-space:nowrap}} #pcons:not(.tutte) tr.oltre{{display:none}} .tecl{{color:var(--tx2);font-size:13px}} #menu{{display:contents}} #menu.hide{{display:none}} #pcopie{{width:100%}} #pcopie.hide{{display:none}} #pcopie h2{{font-size:14px;margin:6px 0}} .avv-sc{{color:#e8b04b;font-size:13px;margin:10px 0 0}} #albsel{{width:100%;max-height:60vh;overflow:auto;border:1px solid var(--bd);border-radius:6px;padding:8px;background:var(--pan);font-size:13px;color:var(--tx2)}} #albsel.hide{{display:none}} #albsel details{{margin:2px 0}} #albsel summary{{cursor:pointer;color:var(--tx)}} #albsel label{{display:block;padding:1px 0 1px 22px}} #albsel .bar{{z-index:1;display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px;position:sticky;top:-8px;background:var(--pan);padding:4px 0}} .segn{{color:var(--tx2);font-size:13px;display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center}} .segn input[type=color]{{width:26px;height:18px;padding:0;border:1px solid var(--bd);background:none;vertical-align:middle}} #legenda{{width:100%;padding:6px 0;border-top:1px dashed var(--bd);font-size:12px;color:var(--tx2)}} #legenda.hide{{display:none}} #legenda p{{margin:3px 0}} #legenda b{{color:var(--tx)}} .lg{{display:inline-block;width:18px;height:11px;border:2px solid var(--bd);border-radius:3px;vertical-align:middle;margin-right:4px}} .aree-nav{{display:flex;flex-wrap:wrap;gap:6px;width:100%}} .crit{{color:var(--tx2);font-size:13px}} .tarea{{margin-left:10px;font-size:11px;padding:1px 6px}}
.ta{{font-size:10px;font-weight:600;white-space:nowrap;margin-left:8px;font-family:-apple-system,sans-serif}} .ta.appr{{color:var(--cv)}} .ta.risp{{color:var(--cg)}} .ta.guarda{{color:var(--tx2)}} .ta.fare{{color:var(--tx)}}
.t.ev{{outline:3px solid var(--cp);outline-offset:3px}} .t.sc{{position:relative}} .t.sc{{margin:6px}} .t.sc::after{{content:'';position:absolute;inset:-7px;border:3px solid var(--ca);border-radius:10px;pointer-events:none}} .t.ev.sc{{outline-offset:11px}} :root{{--cv:#39ff14;--cg:#ffd60a;--cp:#b44dff;--ca:#2fb8ff;--cr:#c08552}}
.t{{position:relative}} .ta.nvt{{background:#5c5953;color:#fff!important;padding:0 6px;border-radius:4px;font-weight:700}}
.t.appr{{background:color-mix(in srgb,var(--cv) 7%,transparent)}} .t.appr.doppio{{background:color-mix(in srgb,var(--cg) 16%,transparent)}} .t.risp{{background:color-mix(in srgb,var(--cg) 8%,transparent)}} .seg{{margin:2px 0;font-size:11px;color:var(--ca)}} .sgx{{font-size:10px;padding:0 5px;margin-left:4px;background:transparent;color:var(--ca);border:1px solid var(--ca);border-radius:4px;cursor:pointer}}
.evb{{margin-left:6px;font:inherit;font-size:13px;background:transparent;color:var(--cp);border:1px solid var(--cp);border-radius:6px;padding:4px 10px;cursor:pointer}}
.fam{{grid-column:1/-1;display:block}} .fam>.t{{max-width:460px;border-color:var(--acc)}}
.rami{{display:flex;flex-direction:column;gap:6px;margin:6px 0 4px 22px;padding-left:26px;border-left:2px solid var(--acc)}}
.ramo{{position:relative;max-width:460px}} .ramo:has(>.fam){{max-width:none}}
.ramo::before{{content:"";position:absolute;left:-26px;top:20px;width:18px;border-top:2px solid var(--acc)}}
.ramo::after{{content:"";position:absolute;left:-9px;top:15px;border:6px solid transparent;border-left:8px solid var(--acc)}}
.rami>.ramo:last-child{{background:linear-gradient(var(--bg),var(--bg)) -28px 22px/4px 100% no-repeat}}
.da{{margin:2px 0;font-size:11.5px;color:var(--tx2)}} .rami .da{{display:none}}
body.v-min .ramo::before{{top:13px}} body.v-min .ramo::after{{top:8px}}
.att{{margin:4px 0;font-size:12.5px;color:#7fb3e0}} .q.q1{{color:#e8b04b}} .q.q4{{color:#e5484d;font-weight:600}} .att.scad{{color:#e5484d;font-weight:600}}
 html.p2 section:not(.hot) .g{{grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:4px}} html.p2 section:not(.hot) .rest{{display:inline}} html.p2 section:not(.hot) .sub,html.p2 section:not(.hot) .serve,html.p2 section:not(.hot) .m,html.p2 section:not(.hot) .comm h3 span{{display:none}} html.p2 section:not(.hot) .t summary{{padding:4px 8px;display:flex;align-items:center;gap:8px}} html.p2 section:not(.hot) .top{{display:contents}} html.p2 section:not(.hot) .t svg{{width:16px;height:16px;flex:none}} html.p2 section:not(.hot) .q{{font-size:11px;order:3;margin-left:auto;letter-spacing:0}} html.p2 section:not(.hot) .t{{border-radius:4px}} html.p2 section:not(.hot) .t h4{{font-size:13px;font-weight:500;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}} html.p2 section:not(.hot) .comm h3{{font-size:17px;margin:14px 0 6px}} html.p2 section:not(.hot) h2{{margin-top:20px}} html.p2 section:not(.hot) .t summary{{display:grid;grid-template-columns:16px 1fr auto auto;grid-template-areas:"i t p q" "i d p q";column-gap:8px;row-gap:0}} html.p2 section:not(.hot) .t svg{{grid-area:i}} html.p2 section:not(.hot) .t h4{{grid-area:t}} html.p2 section:not(.hot) .q{{grid-area:q}} html.p2 section:not(.hot) .pin{{grid-area:p;font-size:11px;margin:0}} html.p2 section:not(.hot) .dt{{display:block;grid-area:d;font-size:10.5px;color:var(--tx2);opacity:.75;font-family:"SF Mono",Menlo,monospace}} html.p2 section:not(.hot) .cache{{grid-area:p;font-size:10px}} html.p2 section:not(.hot) .cache svg.tri{{width:14px!important;height:14px!important}} html.p2 section:not(.hot) .t summary>.da,html.p2 section:not(.hot) .t summary>.nota-t,html.p2 section:not(.hot) .t summary>.att,html.p2 section:not(.hot) .t summary>.seg{{grid-column:2/-1;grid-row:auto;margin:1px 0 0}} html.p2 section:not(.hot) .ramo::before{{top:13px}} html.p2 section:not(.hot) .ramo::after{{top:8px}} html.p2 .t:not([open]) .tok,html.p2 .t:not([open]) .cache{{display:none}} html.p2 .t:not([open]) .m{{font-size:0}} html.p2 .t:not([open]) .m .ta,html.p2 .t:not([open]) .m .aperta{{font-size:11px}} html.p2 section:not(.hot) .t:not([open]) .dt{{font-size:0}} html.p2 section:not(.hot) .t:not([open]) .dt .ta,html.p2 section:not(.hot) .t:not([open]) .dt .aperta{{font-size:10.5px}} html.term{{--bg:#0b0d0c;--pan:#0b0d0c;--bd:#2a332e;--tx:#c9d1c9;--tx2:#7d8a80;--acc:#5fd38d;--cv:#5fd38d;--cg:#e6c84f;--ca:#4fc3d9;--cp:#c678dd}}
 html.term body,html.term button,html.term select,html.term input,html.term h1,html.term h2,html.term h3,html.term h4{{font-family:"SF Mono",Menlo,ui-monospace,monospace!important}}
 html.term body{{font-size:13px}} html.term *{{border-radius:0!important;box-shadow:none!important;text-shadow:none!important;animation:none!important}}
 html.term .t{{--c:#2a332e!important;background:transparent!important;border:1px solid var(--bd)!important;border-left:3px solid var(--bd)!important}}
 html.term .t.appr{{border-color:var(--cv)!important}} html.term .t.risp{{border-color:var(--cg)!important}} html.term .t svg{{stroke:var(--tx2)!important}}
 html.term h2{{font-size:14px;color:var(--acc)!important;text-transform:lowercase}} html.term h2 .tit::before,html.term #working h2::after{{content:""}} html.term h4{{font-size:14px;font-weight:600}}
 html.term .ta{{background:transparent!important;font-weight:600}} html.term .ta.appr{{color:var(--cv)!important}} html.term .ta.risp{{color:var(--cg)!important}} html.term .ta.nvt{{color:var(--ca)!important;border:0!important}}
 html.term .q{{color:var(--cg)!important}}
 html.term nav button,html.term .aree-nav a,html.term .btn,html.term .btn2,html.term .t button{{background:transparent!important;color:var(--tx)!important;border:1px solid var(--bd)!important;font-weight:400!important}}
 html.term nav button:hover,html.term .aree-nav a:hover,html.term .btn:hover,html.term .btn2:hover,html.term .t button:hover,html.term nav button.aperto,html.term nav button.on{{background:var(--acc)!important;color:var(--bg)!important;border-color:var(--acc)!important}}
 html.term nav button#agg{{color:var(--acc)!important;border-color:var(--acc)!important}}
 html.term #prompt{{color:var(--tx2);margin-right:10px;font-weight:400}}
 html.term header .k{{color:var(--acc)!important}} html.term header .k.a{{color:var(--cg)!important}} html.term #saggi-t th{{color:var(--tx2);font-weight:400;text-transform:uppercase}}
html.t2 header{{display:none;position:absolute;left:0;top:46px;z-index:6;background:var(--pan);border:1px solid var(--bd);border-radius:10px;padding:14px 16px;flex-direction:column;align-items:flex-start;gap:10px;max-width:94vw}}
html.t2 header.ap{{display:flex}}
html.t2 nav{{padding:6px 0;gap:6px}}
html.t2,html.t2 body{{overflow-x:clip!important}}
html.t2 #fa,html.t2 #men{{display:none}}
#t2bar{{display:flex;align-items:center;gap:10px;width:100%}}
#t2bar #aspettano{{font-size:15px;color:var(--tx);white-space:nowrap;font-weight:600}}
#t2bar #aspettano .k{{font-size:26px;line-height:1;margin-right:4px}}
#t2bar #aspettano.on{{outline:2px solid var(--cg);outline-offset:4px;border-radius:6px}}
#t2bar #cerca{{flex:1;min-width:60px;max-width:420px;margin-left:auto}}
#t2bar button{{min-width:38px;min-height:34px;font-size:16px}}
#t2sheet{{display:none;position:absolute;right:0;top:46px;z-index:6;background:var(--pan);border:1px solid var(--bd);border-radius:10px;padding:12px;gap:8px;flex-wrap:wrap;max-width:min(560px,94vw)}}
#t2sheet.ap{{display:flex}}
nav>#pcons,nav>#pagt,nav>#opzioni,nav>#legenda,nav>#pcopie{{max-height:calc(100vh / var(--zm,1) - 120px);max-height:calc(100dvh / var(--zm,1) - 120px);overflow-y:auto;overscroll-behavior:contain;width:100%;box-sizing:border-box}}
html.t2 .aree-nav{{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch}}
html.t2 .aree-nav::-webkit-scrollbar{{display:none}}
html.t2 .aree-nav a{{flex:none;white-space:nowrap}}
html.t2.t2s .aree-nav{{display:none}}
html.t2.t2s nav{{padding:2px 0}}
html.t2.t2s #t2bar #aspettano{{font-size:13px}}
html.t2.t2s #t2bar #aspettano .k{{font-size:17px}}
html.t2.t2s #t2bar button,html.t2.t2s #t2bar #cerca{{min-height:26px;padding-top:2px;padding-bottom:2px}}
@media(max-width:700px),(pointer:coarse){{html.t2 body{{padding:0 12px 48px}}
#t2sheet{{position:fixed;left:0;right:0;top:auto;bottom:0;max-width:none;border-radius:16px 16px 0 0;padding:16px 14px calc(18px + env(safe-area-inset-bottom));box-shadow:0 -8px 30px rgba(0,0,0,.45)}}
#t2sheet button,#t2bar button{{min-height:44px;min-width:44px}}
html.t2 .aree-nav a{{padding:9px 12px}}}}
.cmd-ic{{display:inline-flex;gap:6px;margin-left:12px;vertical-align:middle}} .cmd-ic select{{font:600 13px system-ui,sans-serif;min-height:34px;padding:4px 12px;border:1px solid var(--bd);border-radius:8px;background:var(--pan);color:var(--tx);cursor:pointer}}
@media (max-width:767px){{.cmd-ic{{display:flex;margin:8px 0 0}} .cmd-ic select{{min-height:44px}}}}
</style><script>addEventListener("DOMContentLoaded",()=>{{const c=document.querySelector(".cmd-ic");if(!c)return;c.addEventListener("click",e=>e.stopPropagation());c.querySelector("#calde").onchange=e=>{{document.cookie="calde="+e.target.value+";path=/;max-age=31536000;SameSite=Strict";location.reload();}};}});document.documentElement.classList.add("p2");(function(){{var q=location.search;if(/[?&]t2=1/.test(q))localStorage.setItem("t2","1");if(/[?&]t2=0/.test(q))localStorage.setItem("t2","0");if(localStorage.getItem("t2")!=="0")document.documentElement.classList.add("t2");}})();window.zoomA=function(d){{var z=parseFloat(localStorage.getItem("zoom"))||1;z=d===0?1:Math.min(2.5,Math.max(0.5,Math.round((z+d)*10)/10));localStorage.setItem("zoom",z);document.documentElement.style.zoom=z;document.documentElement.style.setProperty("--zm",z);var e=document.getElementById("zv");if(e)e.textContent=Math.round(z*100)+"%";}};document.documentElement.style.zoom=parseFloat(localStorage.getItem("zoom"))||1;document.documentElement.style.setProperty("--zm",parseFloat(localStorage.getItem("zoom"))||1);document.addEventListener("DOMContentLoaded",function(){{var e=document.getElementById("zv");if(e)e.textContent=Math.round((parseFloat(localStorage.getItem("zoom"))||1)*100)+"%";}});{{if(localStorage.getItem("term")==="1"){{localStorage.setItem("tema","term");localStorage.removeItem("term");}}if(localStorage.getItem("tema")==="term")document.documentElement.classList.add("term");}}/* passo 2 adottato il 03/12/2026: un segnale per tessera, aree in elenco */</script></head><body class="{'' if live else 'statico'}">
{VISTA_SW if live else ''}
<header><h1>&#10095; cruscotto daily</h1><span id="ora"></span><span class="per">periodo: <select id="per"><option value="6">6 ore</option><option value="12">12 ore</option><option value="24">24 ore</option><option value="48">48 ore</option><option value="72">72 ore</option><option value="168">1 settimana</option><option value="720">1 mese</option><option value="2160">3 mesi</option><option value="4320">6 mesi</option><option value="dal">dal giorno...</option></select><input type="date" id="dal" class="hide"> &middot; aggiornato {gen}</span>
{AUDIO_LINK}<span><span class="k">{len(righe)}</span> sessioni</span><span id="aspettano" role="button" tabindex="0" style="cursor:pointer" title="mostra solo chi aspetta te (di nuovo per tutte)"><span class="k a">{tot}</span> aspettano te</span></header>
<nav><input id="cerca" type="search" placeholder="cerca..."><button id="fa" title="nasconde le sessioni che non aspettano niente da te">&#9203; solo chi aspetta me</button><button id="agf" title="mostra solo le sessioni con subagenti al lavoro">&#9881; <span id="agn">0</span> agenti al lavoro</button><button id="solosel" title="mostra solo le sessioni della tua selezione (opzioni &rarr; scegli sessioni)">&#9745; solo le mie spuntate</button><button id="agg" title="ricarica adesso i dati delle sessioni">&#8635; aggiorna</button><span class="zoom" title="dimensione del testo su questo dispositivo (resta salvata)"><button onclick="zoomA(-0.1)">A&minus;</button><button id="zv" onclick="zoomA(0)" title="torna al 100%">100%</button><button onclick="zoomA(0.1)">A+</button></span><button id="men" title="opzioni, legenda, copie">&#9776; menu</button><span id="menu" class="hide"><button id="opz" title="viste, ordine, raggruppamento, finestre, tema">&#9881; opzioni</button><button id="leg" title="cosa vogliono dire colori e segni">&#9432; legenda</button><button id="cons" title="token consumati nel periodo scelto, per sessione e per gruppo">&#128202; consumi</button><button id="agm" title="subagenti per tipo negli ultimi 30 giorni: lanci, token, durata, esiti">&#9881; agenti</button>{'<button id="cop" title="copie dei dati sul NAS, solo da questo Mac">&#128450; copie</button>' if (pers or {}).get('_locale') else ''}</span><div id="legenda" class="hide"><p><b>Bordo della tessera</b>: <span class="lg" style="border-color:var(--cv)"></span> verde = da approvare &middot; <span class="lg" style="border-color:var(--cg)"></span> giallo = attende una tua risposta &middot; senza colore con &#9203; 2 h = ferma su un&#39;azione tua da 2 ore &middot; <span class="ta nvt">da guardare</span> = risultato nuovo non ancora aperto</p><p><b>Anelli</b>: <span class="lg" style="outline:2px solid var(--cp);outline-offset:2px"></span> viola = evidenziata da te &middot; <span class="lg" style="outline:2px solid var(--ca);outline-offset:2px"></span> azzurro = segnalata da Claude (la &#10005; la toglie)</p><p><b>Segni</b>: &#128204; fissata &middot; &#128421; finestra aperta &middot; &#9684; token del periodo (clic: radiografia) &middot; frecce = sessione avviata da quella sopra &middot; &#9881; subagenti della sessione nelle ultime 24 ore, "al lavoro" se scritti negli ultimi 90 s (clic: elenco)</p><p><b>In corso</b>: chi aspetta te (da più tempo in alto), poi fissate e attive nelle ultime 12 ore &middot; sotto, le aree &middot; colori, lampeggio e segnali tecnici (cache, contesto) in opzioni &middot; striscia rossa con la percentuale = contesto oltre l&#39;85% della soglia di compattazione (si vede sempre)</p></div><div id="pcons" class="hide">{pann_c}</div><div id="pagt" class="hide">{pannello_agenti(pers.get("_locale", True))}</div><div id="pcopie" class="hide">{'<section id="copie" class="chiuso" data-k="copie"><h2><span class="fr">&#9662;</span> Copie <span class="nota">riservato a questo Mac &middot; copia snella giornaliera sul NAS</span></h2><div id="copie-l" class="nota-c">clic sul titolo per vedere le copie</div></section>' if (pers or {}).get("_locale") else ''}</div><div id="opzioni" class="hide"><span class="vis">vista: <button data-v="min">&#9776; compatta</button><button data-v="med">&#9638; riepilogo</button><button data-v="full">&#9707; tutto</button></span><span class="ord">ordina: <select id="ord"><option value="u-">recenti in alto</option><option value="u+">vecchie in alto</option><option value="az">alfabetico A&rarr;Z</option><option value="man">a mano (trascinamento)</option><option value="a">in attesa prima</option></select></span><span class="crit">raggruppa per: <select id="crit" class="live"><option value="code">gruppi di Code</option><option value="cartelle">cartella di lavoro</option><option value="scelta">scelta mia</option></select> <button id="scegli" class="live" title="spunta le sessioni da mostrare nella vista scelta mia">&#9745; scegli sessioni</button></span><div id="albsel" class="hide"></div><span class="fin">finestre Claude: <select id="fmod" title="come disporle"><option value="auto">automatica</option><option value="principale">principale grande + altre</option><option value="colonne">colonne affiancate</option><option value="griglia">griglia</option></select> <button data-n="2">2</button><button data-n="3">3</button><button data-n="4">4</button><button data-n="6">6</button><button data-n="0">tutte</button> <i id="fn"></i></span><button id="nuova" class="live" title="crea un'area tua">+ area</button><button id="sopra" title="tiene il cruscotto sopra le altre finestre (solo nell'app Cruscotto Daily)">&#128204; sempre sopra</button><span class="segn">segnali: <label title="da approvare"><input type="color" data-var="--cv"> verde <input type="checkbox" data-bl="v"> lampeggia</label><label title="attende risposta"><input type="color" data-var="--cg"> giallo <input type="checkbox" data-bl="g"> lampeggia</label><label title="segnalata da Claude"><input type="color" data-var="--ca"> azzurro <input type="checkbox" data-bl="a"> lampeggia</label><label title="evidenziata da te"><input type="color" data-var="--cp"> viola <input type="checkbox" data-bl="p"> lampeggia</label><button id="ripr" title="colori e lampeggio predefiniti">ripristina predefiniti</button></span><label class="tecl" title="triangolo della cache dei prompt e striscia colorata del contesto: azzurro fino a met&agrave; della soglia di compattazione, ocra verso l&#39;80%, rosso vicino al 100%"><input type="checkbox" id="tec"> mostra segnali tecnici</label><span class="tema">tema: <button data-m="scuro" title="scuro">&#9789;</button><button data-m="chiaro" title="chiaro">&#9728;</button><button data-m="sistema" title="come il sistema">&#9680;</button><button data-m="term" title="terminale">&gt;_</button></span></div><div class="aree-nav">{"".join(nav)}</div></nav>
{"".join(blocchi)}
<div id="avviso"></div>{RX_HTML}


<script>
const H={{"Content-Type":"application/json","X-Cruscotto":"1"}};
function rifiuto(r){{if(!r.ok){{const av=document.getElementById("avviso");av.textContent=r.status==403?"non consentito da questo dispositivo":"non salvato (errore "+r.status+")";av.classList.add("on");setTimeout(()=>av.classList.remove("on"),5000);throw new Error("rifiuto");}}return r;}}
let pend=0,tAuto=Date.now();function nonrete(e){{const av=document.getElementById("avviso");if(av){{av.textContent="non salvato: cruscotto non raggiungibile";av.classList.add("on");setTimeout(()=>av.classList.remove("on"),6000);}}throw e;}}
function post(u,o){{pend++;return new Promise(r=>r(fetch(u,{{method:"POST",headers:H,body:JSON.stringify(o)}}))).catch(nonrete).then(rifiuto).finally(()=>{{pend--;}});}}
function occupato(){{const a=document.getElementById("albsel");return !!(modifica||trasc||pend>0||window.ALB_CARICA||(a&&a.getClientRects().length>0));}}
function act(u){{pend++;return new Promise(r=>r(fetch(u,{{headers:{{"X-Cruscotto":"1"}}}}))).finally(()=>{{pend--;}});}}
function avvisa(m){{const av=document.getElementById("avviso");if(!av)return;av.textContent=m;av.classList.add("on");setTimeout(()=>av.classList.remove("on"),7000);}}
function tema(m){{const era=document.documentElement.classList.contains("term");if((m==="term")!==era){{localStorage.setItem("tema",m);location.reload();return;}}document.documentElement.dataset.tema=m;localStorage.setItem("tema",m);document.querySelectorAll(".tema button").forEach(b=>b.classList.toggle("on",b.dataset.m==m));}}
document.querySelectorAll(".tema button").forEach(b=>b.onclick=()=>tema(b.dataset.m));tema(localStorage.getItem("tema")||"sistema");
const CRIT={js_sicuro(pers.get("criterio") if pers.get("criterio") in ("code", "cartelle", "scelta") else "code")};const SCELTE={js_sicuro([str(x) for x in (pers.get("scelte") or []) if isinstance(x, str)])};const LIVE={'true' if live else 'false'};const LOC={'true' if pers.get('_locale') else 'false'};
const ORE={ore:g};
function oggiLoc(d){{const p=n=>String(n).padStart(2,"0");return d.getFullYear()+"-"+p(d.getMonth()+1)+"-"+p(d.getDate());}}
function oreDal(v){{return Math.max(1,(Date.now()-new Date(v+"T00:00").getTime())/3600000);}}
function vaiOre(h){{if(LIVE&&Math.ceil(h)!=Math.ceil(ORE))location.search="?ore="+Math.ceil(h);}}
(function(){{const sel=document.getElementById("per"),dal=document.getElementById("dal"),pr=[...sel.options].map(o=>o.value);
const sd=localStorage.getItem("dal"),so=localStorage.getItem("ore");
if(LIVE&&!location.search.includes("ore=")){{const h=sd?oreDal(sd):(so?Number(so):null);if(h&&Math.ceil(h)!=Math.ceil(ORE)){{location.search="?ore="+Math.ceil(h);return;}}}}
if(sd){{sel.value="dal";dal.classList.remove("hide");dal.value=sd;}}else if(pr.includes(String(ORE)))sel.value=String(ORE);else{{sel.value="dal";dal.classList.remove("hide");dal.value=oggiLoc(new Date(Date.now()-ORE*3600000));}}
sel.onchange=()=>{{if(sel.value=="dal"){{dal.classList.remove("hide");dal.showPicker&&dal.showPicker();}}else{{localStorage.removeItem("dal");localStorage.setItem("ore",sel.value);vaiOre(Number(sel.value));}}}};
dal.onchange=()=>{{if(dal.value){{localStorage.setItem("dal",dal.value);vaiOre(oreDal(dal.value));}}}};}})();
function sopra(v){{const b=document.getElementById("sopra");if(b)b.classList.toggle("on",v=="1");}}
if(LIVE)fetch("/sopra").then(r=>r.ok?r.text().then(sopra):null).catch(()=>{{}});
document.getElementById("sopra").onclick=e=>{{const b=e.currentTarget;act("/sopra?on="+(b.classList.contains("on")?"0":"1")).then(r=>r.ok?r.text().then(sopra):avvisa(r.status==403?"non consentito da questo dispositivo":"non riuscito")).catch(()=>avvisa("il cruscotto non risponde"));}};
const GG=["domenica","lunedì","martedì","mercoledì","giovedì","venerdì","sabato"];function orologio(){{const d=new Date(),p=n=>String(n).padStart(2,"0");
document.getElementById("ora").innerHTML=p(d.getHours())+":"+p(d.getMinutes())+"<small>"+GG[d.getDay()]+" "+p(d.getDate())+"/"+p(d.getMonth()+1)+"/"+d.getFullYear()+"</small>";}}orologio();setInterval(orologio,15000);
document.querySelectorAll(".t,.fam").forEach((t,i)=>t.dataset.i=i);
// pulsanti della barra: celeste quando il pannello è aperto, grigio quando è chiuso
(function(){{const M={{men:'menu',opz:'opzioni',leg:'legenda',cons:'pcons',cop:'pcopie'}};
function sinc(){{for(const b in M){{const e=document.getElementById(b),p=document.getElementById(M[b]);if(e&&p)e.classList.toggle('aperto',!p.classList.contains('hide'));}}}}
document.addEventListener('click',()=>setTimeout(sinc,0));document.addEventListener('keydown',()=>setTimeout(sinc,0));sinc();}})();
// versione: se il cruscotto viene aggiornato, la pagina si ricarica da sola
let VER=null;if(LIVE)setInterval(()=>fetch("/versione").then(r=>r.text()).then(v=>{{if(VER&&v!==VER){{if(!occupato())location.reload();}}else VER=v;}}).catch(()=>{{}}),20000);
document.querySelectorAll(".hot .t").forEach(t=>t.draggable=false);
// --- cache dei prompt: triangolo nella fascia Working ---
const TRI='<svg class="tri" viewBox="0 0 24 24"><path d="M12 3 22 20H2z" stroke-linejoin="round"/><path d="M12 9v5M12 17v.5" stroke-linecap="round"/></svg>';
let avvisate=new Set(JSON.parse(sessionStorage.getItem("avvisate")||"[]"));
function cache(){{const now=Date.now();let msg=[];document.querySelectorAll(".t[data-cx]").forEach(t=>{{const c=t.querySelector(".cache");if(!c)return;
const rest=(Number(t.dataset.cx)-now)/60000;c.className="cache";t.classList.remove("cx-rosso");
if(rest<=0){{if(rest>-720){{c.classList.add("on","grigio");c.innerHTML=TRI+"scaduta";c.title="cache dei prompt scaduta (stima): il prossimo messaggio riparte da capo";}}}}
else if(rest<=5){{c.classList.add("on","rosso");c.innerHTML=TRI+Math.ceil(rest)+"'";c.title="cache dei prompt in scadenza tra "+Math.ceil(rest)+" min (stima)";t.classList.add("cx-rosso");
if(t.closest(".hot")){{const k=t.dataset.k+":"+t.dataset.cx;if(!avvisate.has(k)){{avvisate.add(k);msg.push((t.querySelector("h4")||{{}}).textContent.trim());}}}}}}
else if(rest<=15){{c.classList.add("on","giallo");c.innerHTML=TRI+Math.ceil(rest)+"'";c.title="cache dei prompt: "+Math.ceil(rest)+" min (stima)";}}}});
sessionStorage.setItem("avvisate",JSON.stringify([...avvisate]));
const av=document.getElementById("avviso");if(msg.length){{av.innerHTML="&#9888; <b>Cache in scadenza</b> (&le; 5 min): "+msg.map(x=>x.replace(/[<>&]/g,"")).join(", ")+"<br><small>clic per chiudere</small>";av.classList.add("on");}}}}
document.getElementById("avviso").onclick=e=>e.currentTarget.classList.remove("on");
cache();setInterval(cache,15000);
// --- ordinamento ---
document.querySelectorAll(".ramo").forEach(r=>{{const x=r.firstElementChild;if(x)["u","a","tt","i","n"].forEach(k=>{{if(x.dataset[k]!=null)r.dataset[k]=x.dataset[k];}});}});
const INCERTO={"true" if (pers or {}).get("_incerto") else "false"};let ORD_MAC={js_sicuro((pers or {}).get("ordine_vista") if (pers or {}).get("ordine_vista") in ("u-", "u+", "az", "man", "a") else "")};
// ultima attivita' di un blocco = la piu' recente fra tutte le sessioni che contiene (figlie comprese)
const um=el=>Math.max(Number(el.dataset.u)||0,...[...el.querySelectorAll(".t")].map(t=>Number(t.dataset.u)||0));
document.querySelectorAll("section[data-k]:not(.hot),.comm").forEach((x,i)=>x.dataset.i0=i);
function ordina(m){{const cron=m=="u-"||m=="u+",sg=m=="u+"?-1:1;
document.querySelectorAll(".g,.rami").forEach(g=>{{const w=!!g.closest("#working");if(w&&!cron)return;const v=(t,k)=>Number(t.dataset[k]);
let tt=[...g.children],testa=[];if(w&&g.parentElement.id=="working"){{testa=tt.filter(t=>t.matches(".t.attesa"));tt=tt.filter(t=>!testa.includes(t));}}  // In corso: chi aspetta te resta in cima, ordinato anche lui per tempo
const cmp=(a,b)=>m=="man"?v(a,"i")-v(b,"i"):cron?sg*(um(b)-um(a)):m=="az"?a.dataset.tt.localeCompare(b.dataset.tt,"it"):(v(b,"a")-v(a,"a"))||(v(b,"u")-v(a,"u"));
tt.sort(cmp);testa.sort(cmp);
testa.concat(tt).forEach(t=>g.appendChild(t));}});
// in ordine di tempo si riordinano anche le commesse dentro l'area e le aree fra loro; negli altri modi tornano com'erano
const blocchi=(xx)=>{{if(!xx.length)return;const p=xx[0].parentElement,dopo=xx[xx.length-1].nextSibling;xx.sort((a,b)=>cron?sg*(um(b)-um(a)):a.dataset.i0-b.dataset.i0);xx.forEach(x=>p.insertBefore(x,dopo));}};
document.querySelectorAll("section[data-k]:not(.hot)").forEach(s=>blocchi([...s.children].filter(x=>x.matches(".comm"))));
const ss=[...document.querySelectorAll("section[data-k]:not(.hot)")];const pp=new Set(ss.map(x=>x.parentElement));pp.forEach(p=>blocchi(ss.filter(x=>x.parentElement===p)));
if(LIVE&&LOC&&!INCERTO&&m!==ORD_MAC){{ORD_MAC=m;post("/personalizza",{{tipo:"ordine",valore:m}}).catch(()=>{{}});}}  // lo Stream Deck segue l'ordine scelto qui
localStorage.setItem("ord",m);}}
document.querySelectorAll(".fam").forEach(f=>{{const v=f.querySelector(".t");f.dataset.i=v?v.dataset.i:0;}});
const so=document.getElementById("ord");const om=LOC&&ORD_MAC?ORD_MAC:localStorage.getItem("ord");so.value=["u-","u+","az","man","a"].includes(om)?om:"u-";so.onchange=()=>ordina(so.value);ordina(so.value);
function attese(){{const n=Date.now();document.querySelectorAll(".q[data-ms]").forEach(q=>{{const m=Math.max(0,(n-+q.dataset.ms)/60000);
q.textContent="\u23F3 "+(m<60?Math.round(m)+" min":m<1440?Math.floor(m/60)+" h":Math.floor(m/1440)+" g");q.classList.toggle("q1",m>=60&&m<240);q.classList.toggle("q4",m>=240);}});}}
attese();setInterval(attese,60000);
// --- filtri: solo in attesa e cerca (restano attivi dopo l'aggiornamento automatico) ---
const fa=document.getElementById("fa"),ce=document.getElementById("cerca");
function filtra(){{const on=fa.classList.contains("on"),q=ce.value.trim().toLowerCase();
const inCorso=new Set([...document.querySelectorAll("#working .t")].map(t=>t.dataset.k));
// con "solo chi aspetta me" ogni sessione compare una volta: le copie nelle aree di quelle già in In corso si nascondono
document.querySelectorAll(".t").forEach(t=>t.classList.toggle("hide",(on&&!t.classList.contains("attesa"))||(on&&!t.closest("#working")&&inCorso.has(t.dataset.k))||(q&&!t.dataset.tt.includes(q))));
document.querySelectorAll(".fam").forEach(f=>f.classList.toggle("hide",!f.querySelector(".t:not(.hide)")));
document.querySelectorAll(".comm,section:not(#copie)").forEach(s=>s.classList.toggle("hide",(on||q)&&!s.querySelector(".t:not(.hide)")));
localStorage.setItem("soloq",on?"1":"0");sessionStorage.setItem("cerca",ce.value);}}
fa.classList.toggle("on",localStorage.getItem("soloq")=="1");ce.value=sessionStorage.getItem("cerca")||"";
fa.onclick=()=>{{fa.classList.toggle("on");filtra();}};ce.oninput=filtra;
function vista(v){{document.body.classList.remove("v-min","v-med","v-full");document.body.classList.add("v-"+v);
document.querySelectorAll(".vis button").forEach(b=>b.classList.toggle("on",b.dataset.v==v));
document.querySelectorAll(".t").forEach(t=>t.open=(v=="full"));localStorage.setItem("vista",v);}}
document.querySelectorAll(".vis button").forEach(b=>b.onclick=()=>vista(b.dataset.v));vista(localStorage.getItem("vista")||"med");
// tessere aperte: si riaprono dopo l'aggiornamento automatico
const aperte=new Set(JSON.parse(sessionStorage.getItem("aperte")||"[]"));
function visto(t){{if(!LIVE||!LOC||!t||!t.classList.contains("nv"))return;post("/personalizza",{{tipo:"visto",id:t.dataset.k,u:+t.dataset.u}}).then(()=>{{document.querySelectorAll('.t[data-k="'+t.dataset.k+'"]').forEach(x=>{{x.classList.remove("nv");x.querySelectorAll(".ta.nvt").forEach(s=>s.remove());}});}}).catch(()=>{{}});}}
document.querySelectorAll(".t").forEach(t=>{{const su=t.querySelector("summary");if(su)su.addEventListener("click",e=>{{if(!t.open&&!e.target.closest("button,a,input"))visto(t);}});}});

document.querySelectorAll(".t").forEach(t=>{{if(aperte.has(t.dataset.k))t.open=true;t.addEventListener("toggle",()=>{{if(document.body.classList.contains("v-full"))return;t.open?aperte.add(t.dataset.k):aperte.delete(t.dataset.k);sessionStorage.setItem("aperte",JSON.stringify([...aperte]));}});}});
filtra();
// --- chiudi / apri gruppi (clic sul titolo) ---
const chiusi=new Set(JSON.parse(localStorage.getItem("chiusi")||"[]"));
function chiaveG(el){{return el.matches("section")?"a:"+el.dataset.k:"c:"+el.dataset.k;}}
document.querySelectorAll("section,.comm").forEach(el=>{{if(chiusi.has(chiaveG(el)))el.classList.add("chiuso");
const h=el.querySelector(":scope>h2,:scope>h3");if(!h)return;h.addEventListener("click",e=>{{if(e.target.closest("button,[contenteditable=true]"))return;
el.classList.toggle("chiuso");el.classList.contains("chiuso")?chiusi.add(chiaveG(el)):chiusi.delete(chiaveG(el));localStorage.setItem("chiusi",JSON.stringify([...chiusi]));}});}});
// --- rinomina e note (in linea: la finestra dell'app non mostra i riquadri di dialogo) ---
let modifica=false;
function inLinea(el,valore,salvaFn){{modifica=true;el.contentEditable="true";el.textContent=valore;el.focus();document.getSelection().selectAllChildren(el);
let finito=false;const fine=ok=>{{if(finito)return;finito=true;const kd=el.onkeydown,bl=el.onblur;el.contentEditable="false";modifica=false;el.onkeydown=el.onblur=null;if(ok&&el.textContent.trim().length>500){{finito=false;modifica=true;el.contentEditable="true";el.onkeydown=kd;el.focus();avvisa("testo di "+el.textContent.trim().length+" caratteri: il massimo è 500, accorcialo");return;}}
if(ok){{modifica=true;salvaFn(el.textContent.trim()).then(()=>location.reload(),()=>{{finito=false;modifica=true;el.contentEditable="true";el.onkeydown=kd;el.onblur=null;el.focus();avvisa("non salvato: il testo resta in modifica, premi Invio per riprovare o Esc per annullare");}});}}else location.reload();}};
el.onkeydown=e=>{{if(e.key=="Enter"){{e.preventDefault();fine(true);}}if(e.key=="Escape"){{e.preventDefault();fine(false);}}}};el.onblur=()=>fine(true);}}
document.querySelectorAll("button.ed[data-chiave]").forEach(b=>b.onclick=e=>{{e.stopPropagation();const t=b.parentNode.querySelector(".tit");inLinea(t,t.textContent,v=>post("/personalizza",{{tipo:"nome",chiave:b.dataset.chiave,valore:v}}));}});
document.querySelectorAll("button.ed[data-nota]").forEach(b=>b.onclick=e=>{{e.stopPropagation();if(modifica)return;const c=b.closest(".comm");let p=c.querySelector(".nota-c");if(!p){{p=document.createElement("p");p.className="nota-c";c.querySelector("h3").after(p);}}
inLinea(p,b.dataset.v,v=>post("/personalizza",{{tipo:"nota",chiave:b.dataset.nota,valore:v}}));}});
document.querySelectorAll("button.nt").forEach(b=>b.onclick=e=>{{e.preventDefault();if(modifica)return;const t=b.closest(".t");let p=t.querySelector(".nota-t");if(!p){{p=document.createElement("p");p.className="nota-t";t.querySelector("summary").appendChild(p);}}
inLinea(p,b.dataset.v,v=>post("/personalizza",{{tipo:"nota",chiave:b.dataset.id,valore:v}}));}});
document.getElementById("nuova").onclick=()=>{{const s=document.createElement("section");s.innerHTML='<h2><span class="tit"></span></h2>';{{const rif=document.querySelector("body>section:not(.hot):not(#copie)")||document.querySelector("section:not(.hot):not(#copie)");if(rif)rif.before(s);else document.body.appendChild(s);}}
inLinea(s.querySelector(".tit"),"Nuova area",v=>v?post("/personalizza",{{tipo:"area",valore:v}}):Promise.resolve());}};
// --- finestre e azioni ---
const fm=document.getElementById("fmod");fm.value=localStorage.getItem("fmod")||"auto";fm.onchange=()=>localStorage.setItem("fmod",fm.value);
document.querySelectorAll(".tarea").forEach(b=>b.onclick=e=>{{e.preventDefault();e.stopPropagation();if(!b.dataset.ok){{b.dataset.ok=1;b.textContent="confermi? clic di nuovo";setTimeout(()=>{{delete b.dataset.ok;b.innerHTML="&#10005; elimina area";}},4000);return;}}post("/personalizza",{{tipo:"togli_area",k:b.dataset.k}}).then(()=>location.reload());}});
document.querySelectorAll(".fin button").forEach(b=>b.onclick=()=>act("/disponi?n="+b.dataset.n+"&m="+document.getElementById("fmod").value).then(r=>r.json()).then(j=>{{
document.getElementById("fn").textContent=j.errore?("errore: "+j.errore):(j.disposte+" di "+j.finestre+" aperte"+(j.griglia?" · griglia "+j.griglia:"")+(j.disposte<j.finestre?" (le altre non entrano)":""));}}).catch(()=>{{document.getElementById("fn").textContent="servizio non raggiungibile";}}));
document.querySelectorAll("a.apri").forEach(a=>a.onclick=e=>{{if(!LIVE)return;e.preventDefault();const av=document.getElementById("avviso");av.innerHTML="apro la sessione...";av.classList.add("on");
act("/apri?id="+encodeURIComponent(a.dataset.id)+"&t="+encodeURIComponent(a.dataset.t)+"&m="+(a.dataset.m||"qui")).then(r=>r.text().then(m=>{{av.textContent=m||(r.ok?"fatto":"non aperta");if(r.ok)visto(a.closest(".t"));setTimeout(()=>av.classList.remove("on"),r.ok?5000:9000);}})).catch(()=>{{av.textContent="servizio non raggiungibile";}});}});
document.querySelectorAll("button.fx").forEach(b=>b.onclick=e=>{{e.preventDefault();post("/fissa",{{id:b.dataset.id,on:b.dataset.on=="1"}}).then(()=>location.reload());}});
if(LIVE)fetch("/finestre").then(r=>r.json()).then(nomi=>{{if(!Array.isArray(nomi))return;document.querySelectorAll("a.btn.apri").forEach(a=>{{
const t=a.closest(".t"),c=nomi.includes(a.dataset.t);t.classList.toggle("win",c);a.innerHTML=c?"&#8599; porta avanti":"&#8599; apri";}});}}).catch(()=>{{}});
document.querySelectorAll("button.sgx").forEach(b=>b.onclick=e=>{{e.preventDefault();e.stopPropagation();post("/personalizza",{{tipo:"segnala",id:b.dataset.id,on:false}}).then(()=>location.reload());}});
document.querySelectorAll("button.evb").forEach(b=>b.onclick=e=>{{e.preventDefault();post("/personalizza",{{tipo:"evidenzia",id:b.dataset.id,on:b.dataset.on=="1"}}).then(()=>location.reload());}});
document.querySelectorAll("button.ok").forEach(b=>b.onclick=e=>{{e.preventDefault();post("/fatto",{{id:b.dataset.id,ult:b.dataset.u?Number(b.dataset.u):null}}).then(()=>location.reload());}});
// --- trascinamento: riordino nello stesso gruppo, spostamento su un altro gruppo ---
let trasc=null,meta=null,rilasciato=false;
function salva(){{if(!LIVE)return;const o={{aree:[],comm:{{}},tess:{{}}}};
document.querySelectorAll("section:not(.hot)").forEach(s=>{{if(!s.dataset.k)return;o.aree.push(s.dataset.k);o.comm[s.dataset.k]=[...s.querySelectorAll(".comm")].map(c=>c.dataset.k);
s.querySelectorAll(".comm").forEach(c=>o.tess[c.dataset.k]=[...c.querySelectorAll(".t")].map(t=>t.dataset.k));}});
post("/ordine",o);}}
document.addEventListener("dragstart",e=>{{const b=e.target.closest&&(e.target.closest(".t")||e.target.closest(".comm")||e.target.closest("section"));
if(!b||b.closest(".hot")||modifica){{e.preventDefault();return;}}trasc=b;rilasciato=false;b.classList.add("drag");e.stopPropagation();}});
document.addEventListener("dragend",()=>{{document.querySelectorAll(".su").forEach(x=>x.classList.remove("su"));if(!trasc)return;trasc.classList.remove("drag");const t=trasc,m=meta;trasc=null;meta=null;
if(!rilasciato){{location.reload();return;}}if(m){{post("/personalizza",m).then(()=>location.reload());}}else salva();}});
document.addEventListener("dragover",e=>{{if(!trasc)return;const cls=trasc.matches(".t")?".t":trasc.matches(".comm")?".comm":"section";
document.querySelectorAll(".su").forEach(x=>x.classList.remove("su"));meta=null;
if(cls!="section"){{const dest=cls==".t"?e.target.closest(".comm,section"):e.target.closest("section");const mio=cls==".t"?trasc.closest(".comm"):trasc.closest("section");
if(dest&&!dest.closest(".hot,#copie")&&dest!==mio&&!(cls==".t"&&dest.matches("section")&&dest===trasc.closest("section")&&!e.target.closest(".comm"))){{e.preventDefault();dest.classList.add("su");
const area=(dest.matches("section")?dest:dest.closest("section")).dataset.k;
meta=cls==".t"?{{tipo:"sposta",id:trasc.dataset.k,area:area,comm:dest.matches(".comm")?dest.dataset.k:""}}:{{tipo:"sposta",id:"c:"+trasc.dataset.k,area:area}};return;}}}}
const dove=e.target.closest(cls);if(!dove||dove===trasc||dove.matches(".hot")||dove.parentNode!==trasc.parentNode)return;e.preventDefault();
const r=dove.getBoundingClientRect();const dopo=cls===".t"?(e.clientX>r.left+r.width/2):(e.clientY>r.top+r.height/2);
dove.parentNode.insertBefore(trasc,dopo?dove.nextSibling:dove);}});
document.addEventListener("drop",e=>{{if(trasc){{e.preventDefault();rilasciato=true;}}}});
document.getElementById("agg").onclick=()=>location.reload();
addEventListener("beforeunload",()=>{{try{{sessionStorage.setItem("stato",JSON.stringify({{y:scrollY,aperte:[...document.querySelectorAll("details.t[open]")].map(d=>d.dataset.k)}}));}}catch(e){{}}}});
{{try{{const st=JSON.parse(sessionStorage.getItem("stato")||"null");sessionStorage.removeItem("stato");if(st){{(st.aperte||[]).forEach(k=>document.querySelectorAll('details.t[data-k="'+CSS.escape(k)+'"]').forEach(d=>d.open=true));requestAnimationFrame(()=>scrollTo(0,st.y||0));}}}}catch(e){{}}}}
const opz=document.getElementById("opzioni");opz.classList.add("hide");
const lgd=document.getElementById("legenda");lgd.classList.add("hide");document.getElementById("leg").onclick=()=>{{lgd.classList.toggle("hide");}};
const PRED={{"--cv":"#39ff14","--cg":"#ffd60a","--cp":"#b44dff","--ca":"#2fb8ff"}},PBL={{v:0,g:0,a:0,p:0}};
function segnali(){{const c=JSON.parse(localStorage.getItem("colori")||"{{}}"),b=Object.assign({{}},PBL,JSON.parse(localStorage.getItem("lampeggio")||"{{}}"));
for(const k in PRED){{document.documentElement.style.setProperty(k,c[k]||PRED[k]);const i=document.querySelector('input[data-var="'+k+'"]');if(i)i.value=c[k]||PRED[k];}}
for(const k in PBL){{document.documentElement.classList.toggle("bl-"+k,!!b[k]);const i=document.querySelector('input[data-bl="'+k+'"]');if(i)i.checked=!!b[k];}}}}
segnali();document.querySelectorAll("input[data-var]").forEach(i=>i.oninput=()=>{{const c=JSON.parse(localStorage.getItem("colori")||"{{}}");c[i.dataset.var]=i.value;localStorage.setItem("colori",JSON.stringify(c));segnali();}});
document.querySelectorAll("input[data-bl]").forEach(i=>i.onchange=()=>{{const b=JSON.parse(localStorage.getItem("lampeggio")||"{{}}");b[i.dataset.bl]=i.checked?1:0;localStorage.setItem("lampeggio",JSON.stringify(b));segnali();}});
document.getElementById("ripr").onclick=()=>{{localStorage.removeItem("colori");localStorage.removeItem("lampeggio");segnali();}};
document.getElementById("opz").onclick=()=>{{opz.classList.toggle("hide");}};
const pannelli=[["opzioni","opz"],["legenda","leg"]];
function chiudiPannelli(e){{pannelli.forEach(([p,b])=>{{const el=document.getElementById(p);if(!el||el.classList.contains("hide"))return;if(e&&(el.contains(e.target)||e.target.closest("#"+b+",#men")))return;el.classList.add("hide");}});if(typeof sinc==="function")sinc();}}
document.addEventListener("click",e=>chiudiPannelli(e));document.addEventListener("keydown",e=>{{if(e.key==="Escape")chiudiPannelli(null);}});
{{const asp=document.getElementById("aspettano");if(asp){{const f=()=>document.getElementById("fa").click();asp.onclick=f;asp.onkeydown=e=>{{if(e.key==="Enter")f();}};}}}}
const tec=document.getElementById("tec");document.documentElement.classList.toggle("tec",localStorage.getItem("tec")=="1");tec.checked=localStorage.getItem("tec")=="1";
tec.onchange=()=>{{localStorage.setItem("tec",tec.checked?"1":"0");document.documentElement.classList.toggle("tec",tec.checked);}};
const pcn=document.getElementById("pcons");document.getElementById("cons").onclick=()=>pcn.classList.toggle("hide");
{{const pa=document.getElementById("pagt"),ba=document.getElementById("agm");if(pa&&ba)ba.onclick=()=>{{pa.classList.toggle("hide");if(!pa.classList.contains("hide")&&/in calcolo/.test(pa.textContent))fetch(location.href,{{headers:{{"X-Sfondo":"1"}}}}).then(r=>r.text()).then(t=>{{const n=new DOMParser().parseFromString(t,"text/html").getElementById("pagt");if(n&&!/in calcolo/.test(n.textContent))pa.innerHTML=n.innerHTML;}}).catch(()=>{{}});}};}}
const tc=document.getElementById("tutte-c");if(tc)tc.onclick=()=>{{pcn.classList.toggle("tutte");tc.textContent=pcn.classList.contains("tutte")?"solo le prime 10":"mostra tutte";}};
const men=document.getElementById("menu");men.classList.toggle("hide",localStorage.getItem("menu")!="1");
document.getElementById("men").onclick=()=>{{men.classList.toggle("hide");localStorage.setItem("menu",men.classList.contains("hide")?"0":"1");}};
const cb=document.getElementById("cop"),pc=document.getElementById("pcopie");if(cb)cb.onclick=()=>{{pc.classList.toggle("hide");const cs=document.getElementById("copie");if(!pc.classList.contains("hide")&&cs&&cs.classList.contains("chiuso"))cs.querySelector("h2").click();}};
const alb=document.getElementById("albsel");
document.getElementById("scegli").onclick=()=>{{if(!alb.classList.contains("hide")){{alb.classList.add("hide");return;}}
const oreSel=localStorage.getItem("oreSel")||"72";window.ALB_CARICA=true;
fetch("/elenco.json?ore="+oreSel).then(r=>r.json()).catch(e=>{{window.ALB_CARICA=false;avvisa("elenco non caricato: riprova");throw e;}}).then(el=>{{const sc=new Set(window.SC_LAV||SCELTE);alb.textContent="";
const bar=document.createElement("div");bar.className="bar";const q=document.createElement("input");q.type="search";q.placeholder="filtra...";
const sv=document.createElement("button");sv.textContent="salva selezione";const nn=document.createElement("button");nn.textContent="togli tutte";
const pr=document.createElement("select");[["24","24 ore"],["72","72 ore"],["168","1 settimana"],["360","15 giorni"],["720","1 mese"]].forEach(([v,t])=>{{const o=document.createElement("option");o.value=v;o.textContent="attive nelle ultime "+t;pr.append(o);}});pr.value=oreSel;
pr.onchange=()=>{{alb.querySelectorAll("label input").forEach(x=>x.checked?sc.add(x.value):sc.delete(x.value));window.SC_LAV=[...sc];localStorage.setItem("oreSel",pr.value);alb.classList.add("hide");document.getElementById("scegli").click();}};
bar.append(pr,q,sv,nn);alb.append(bar);const gr=Object.create(null);
el.sort((a,b)=>b.u-a.u).forEach(s=>{{(gr[s.g||"Non assegnate"]=gr[s.g||"Non assegnate"]||[]).push(s);}});
Object.keys(gr).sort((a,b)=>a=="Non assegnate"?1:b=="Non assegnate"?-1:a.localeCompare(b)).forEach(g=>{{
const d=document.createElement("details");const su=document.createElement("summary");const ga=document.createElement("input");ga.type="checkbox";
su.append(ga," "+g+" ("+gr[g].length+")");d.append(su);const cs=[];
gr[g].forEach(s=>{{const l=document.createElement("label");const c=document.createElement("input");c.type="checkbox";c.value=s.id;c.checked=sc.has(s.id);
l.append(c," "+(s.t||s.id)+" ");const dt=document.createElement("i");dt.textContent=new Date(s.u).toLocaleDateString("it-IT");l.append(dt);d.append(l);cs.push(c);
c.onchange=()=>{{ga.checked=cs.every(x=>x.checked);ga.indeterminate=!ga.checked&&cs.some(x=>x.checked);}};}});
const st=()=>{{ga.checked=cs.every(x=>x.checked);ga.indeterminate=!ga.checked&&cs.some(x=>x.checked);}};st();if(cs.some(x=>x.checked))d.open=true;
ga.onclick=e=>{{e.stopPropagation();cs.forEach(x=>x.checked=ga.checked);ga.indeterminate=false;}};alb.append(d);}});
q.oninput=()=>{{const t=q.value.toLowerCase();alb.querySelectorAll("label").forEach(l=>l.style.display=l.textContent.toLowerCase().includes(t)?"":"none");alb.querySelectorAll("details").forEach(d=>d.open=!!t||d.open);}};
nn.onclick=()=>{{sc.clear();alb.querySelectorAll("label input").forEach(x=>x.checked=false);}};
sv.onclick=()=>{{alb.querySelectorAll("label input").forEach(x=>x.checked?sc.add(x.value):sc.delete(x.value));const v=[...sc];  // anche le spunte fatte con un periodo più ampio
post("/personalizza",{{tipo:"scelte",valore:v}}).then(()=>location.reload());}};
alb.classList.remove("hide");window.ALB_CARICA=false;}}).catch(()=>{{window.ALB_CARICA=false;}});}};
const ss=document.getElementById("solosel");ss.classList.toggle("on",CRIT=="scelta");if(!LOC)ss.style.display="none";
ss.onclick=()=>{{let v;if(CRIT=="scelta"){{v=localStorage.getItem("critPrima")||"code";}}else{{localStorage.setItem("critPrima",CRIT);v="scelta";}}post("/personalizza",{{tipo:"criterio",valore:v}}).then(()=>location.reload());}};
const crit=document.getElementById("crit");crit.value=CRIT;crit.onchange=()=>post("/personalizza",{{tipo:"criterio",valore:crit.value}}).then(()=>location.reload());
const cp=document.getElementById("copie");if(cp){{chiusi.add("a:copie");cp.querySelector("h2").addEventListener("click",()=>{{if(cp.classList.contains("chiuso"))return;
fetch("/copie").then(r=>r.json()).then(j=>{{const l=document.getElementById("copie-l");const mk=(tag,txt,ds)=>{{const x=document.createElement(tag);if(txt)x.textContent=txt;Object.assign(x.dataset,ds||{{}});if(tag=="a")x.href="#";return x;}};
l.textContent="";const h=mk("div");h.append(mk("a","apri la cartella "+j.cartella,{{f:""}})," · ");const o=mk("a","fai una copia adesso");o.id="copia-ora";h.append(o);l.append(h);
(j.copie||[]).forEach(c=>{{const d=mk("div",(c.tipo=="settimanali"?"settimanale ":"giornaliera ")+c.data+" · "+c.kb+" KB · ");d.append(mk("a","mostra nel Finder",{{f:String(c.nome),tipo:String(c.tipo)}}));l.append(d);}});
if(!(j.copie||[]).length)l.append("nessuna copia ancora");
l.querySelectorAll("a[data-f]").forEach(a=>a.onclick=e=>{{e.preventDefault();act("/copie/apri?f="+encodeURIComponent(a.dataset.f)+"&tipo="+a.dataset.tipo).then(r=>{{if(!r.ok)r.text().then(m=>avvisa(m||"non aperta"));}}).catch(()=>avvisa("il cruscotto non risponde"));}});
document.getElementById("copia-ora").onclick=e=>{{e.preventDefault();act("/copie/ora").then(r=>r.ok?(cp.classList.add("chiuso"),cp.querySelector("h2").click()):r.text().then(m=>avvisa("Copia non fatta: "+(m||"errore "+r.status)))).catch(()=>avvisa("Copia non fatta: il cruscotto non risponde"));}};}});}});}}
// aggiornamento automatico ogni minuto (filtri, tessere aperte e gruppi chiusi restano)
let ultCerca=0;ce.addEventListener("input",()=>ultCerca=Date.now());
// ricarica solo se i dati delle sessioni sono cambiati (confronto della parte con le tessere, senza orari della testata)
const impronta=t=>{{const i=t.indexOf("<section"),j=t.indexOf('id="avviso"');return i<0||j<0?t:t.slice(i,j);}};
let IMPR=null;if(LIVE)fetch(location.href).then(r=>r.text()).then(t=>IMPR=impronta(t)).catch(()=>{{}});
if(LIVE)setInterval(()=>{{if(occupato()||(document.activeElement===ce&&ce.value&&Date.now()-ultCerca<120000))return;
 fetch(location.href,{{headers:{{"X-Sfondo":"1"}}}}).then(r=>r.text()).then(t=>{{const n=impronta(t);if(IMPR!==null&&n!==IMPR){{if(!occupato())location.reload();}}else IMPR=n;}}).catch(()=>{{}});}},45000);
if(document.documentElement.classList.contains("term")){{
 const T={{appr:"[APPROVA]",risp:"[RISPOSTA]",nvt:"[NUOVO]"}};document.querySelectorAll(".ta").forEach(x=>{{for(const k in T)if(x.classList.contains(k))x.textContent=T[k];}});
 const h1=document.querySelector("header h1");if(h1)h1.innerHTML='<span id="prompt">~/cruscotto $</span>cruscotto daily<i style="display:inline-block;width:.6em;height:1em;background:var(--acc);vertical-align:-2px;margin-left:6px"></i>';}}
const ORE_P={min(float(ore), 720)};{RX_JS}{AG_JS}{AVVISO_JS if MODELLI else ''}</script><script>(function(){{if(!document.documentElement.classList.contains("t2"))return;
const nav=document.querySelector("nav"),hdr=document.querySelector("header"),$=i=>document.getElementById(i);if(!nav||!hdr)return;
const bar=document.createElement("div");bar.id="t2bar";const sh=document.createElement("div");sh.id="t2sheet";
const st=document.createElement("button");st.id="t2st";st.textContent="◐";st.title="stato: ora, periodo, aggiornamento, saggi";
const pi=document.createElement("button");pi.id="t2pi";pi.textContent="⋯";pi.title="filtri, zoom, opzioni, legenda, consumi, agenti";
const asp=$("aspettano"),ce=$("cerca");if(asp)bar.appendChild(asp);if(ce)bar.appendChild(ce);bar.appendChild(st);bar.appendChild(pi);
["agf","solosel","agg"].forEach(i=>{{const e=$(i);if(e)sh.appendChild(e);}});const z=nav.querySelector(".zoom");if(z)sh.appendChild(z);const m=$("menu");if(m){{m.classList.remove("hide");sh.appendChild(m);}}
const nt=document.createElement("button");nt.textContent="← testata di prima";nt.title="torna alla testata precedente (anteprima)";nt.onclick=()=>{{location.search="?t2=0";}};sh.appendChild(nt);
nav.prepend(bar);bar.after(sh);sh.after(hdr);
const an=nav.querySelector(".aree-nav");if(an){{[...an.children].filter(a=>a.querySelector("i")).reverse().forEach(a=>an.prepend(a));}}
const chiudi=()=>{{sh.classList.remove("ap");hdr.classList.remove("ap");}};
const PAN=["opzioni","legenda","pcons","pagt","pcopie"],aperti=()=>PAN.map($).filter(p=>p&&!p.classList.contains("hide"));
const segno=()=>{{const a=sh.classList.contains("ap")||aperti().length>0;pi.textContent=a?"✕":"⋯";pi.setAttribute("aria-expanded",a);pi.title=a?"chiudi il menu":"apri il menu: filtri, zoom, opzioni, legenda, consumi, agenti";}};
pi.onclick=e=>{{e.stopPropagation();hdr.classList.remove("ap");const a=aperti();if(a.length||sh.classList.contains("ap")){{a.forEach(p=>p.classList.add("hide"));sh.classList.remove("ap");}}else sh.classList.add("ap");}};
{{const ob=new MutationObserver(segno);[sh,...PAN.map($).filter(Boolean)].forEach(x=>ob.observe(x,{{attributes:true,attributeFilter:["class"]}}));segno();}}
st.onclick=e=>{{e.stopPropagation();sh.classList.remove("ap");hdr.classList.toggle("ap");}};
sh.addEventListener("click",e=>{{const b=e.target.closest("button");if(b&&!b.closest(".zoom"))sh.classList.remove("ap");}});
document.addEventListener("click",e=>{{if(!e.target.closest("#t2sheet,#t2bar,header"))chiudi();}});
document.addEventListener("keydown",e=>{{if(e.key==="Escape")chiudi();}});
const fa=$("fa");if(fa&&asp){{const sinc=()=>asp.classList.toggle("on",fa.classList.contains("on"));new MutationObserver(sinc).observe(fa,{{attributes:true}});sinc();}}
let r=false;addEventListener("scroll",()=>{{const y=scrollY;if(!r&&y>140){{r=true;document.documentElement.classList.add("t2s");}}else if(r&&y<30){{r=false;document.documentElement.classList.remove("t2s");}}}},{{passive:true}});
}})();</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ore", type=float, default=48)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "cruscotto.html"))
    a = ap.parse_args()
    righe = carica(a.ore)
    a.out = os.path.abspath(a.out)  # anche un semplice nome di file ha la sua cartella
    cart = os.path.dirname(a.out)
    radice = "/".join(cart.split("/")[:3])
    if cart.startswith("/Volumes/") and not os.path.ismount(radice):
        raise SystemExit(f"{radice} non è montato: non scrivo {a.out}")
    os.makedirs(cart, exist_ok=True)
    testo = pagina(righe, a.ore)  # prima la pagina intera, poi la scrittura: un errore non cancella l'ultima copia buona
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(testo)
    piattaforma.sostituisci(tmp, a.out)
    print(f"{a.out}: {len(righe)} sessioni, {sum(r['attesa'] for r in righe)} in attesa")


if __name__ == "__main__":
    main()
