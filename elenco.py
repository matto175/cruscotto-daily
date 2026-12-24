"""Elenco unico delle sessioni (23/12/2026): i dati, già ragionati, per le viste Standard e Sviluppatore.

Una sessione compare una volta sola. Stati: aspetta, lavora, recente, ferma. Se aspettano sia una figlia sia la sua
principale si mostra la figlia: la principale è "coperta" (cop) e la casella della figlia lo dice ("anche").
Funziona anche dove Codex, o gli stati "al lavoro", non ci sono: quei dati mancano e basta.
"""
import hashlib, json, os, sqlite3, time

import cruscotto

LED = os.path.expanduser("~/claude-status-led/state.json")
AL_LAVORO_MAX = 3 * 3600


def _al_lavoro():
    try:
        with open(LED, encoding="utf-8") as f:
            st = json.load(f)
        return {k for k, v in st.items() if isinstance(v, dict) and v.get("s") == "Y" and time.time() - float(v.get("t") or 0) < AL_LAVORO_MAX}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def _scritta_ora(cli):
    """Dove il segnale degli hook non c'è: al lavoro = conversazione scritta negli ultimi 90 secondi."""
    try:
        p = cruscotto.cache_ia._trova(cli)
        return bool(p) and time.time() - os.path.getmtime(p) < 90
    except Exception:
        return False


def _chiusa(fatti, i, ms):
    f = fatti.get(i)
    return isinstance(f, (int, float)) and int(ms) <= f


def _nomi_aree(pers):
    nomi = pers.get("nomi") if isinstance(pers.get("nomi"), dict) else {}
    a_mano = {str(x.get("k")): str(x.get("nome") or x.get("k")) for x in (pers.get("aree") or []) if isinstance(x, dict)}
    return nomi, a_mano


def _claude(ore, pers, fatti):
    nomi, a_mano = _nomi_aree(pers)
    lav, segnale = _al_lavoro(), os.path.exists(LED)
    scelte = list(pers.get("scelte") or []) if pers.get("criterio") == "scelta" else None
    rr = cruscotto.carica(ore, scelte or [], pers)
    auto = {}  # chiave dell'area -> nome: gruppi di Code oppure dischi e cartelle
    for r in rr:
        if pers.get("criterio") == "cartelle":
            d = cruscotto.radice(r["cwd"])
            auto[cruscotto.chiave_gruppo("d:" + d)] = d
        elif r["gruppo"]:
            auto[cruscotto.chiave_gruppo(r["gruppo"])] = r["gruppo"]
    try:  # un gruppo può contenere, nel periodo, solo figlie che lo ereditano
        for g in set(cruscotto.gruppi().values()):
            auto.setdefault(cruscotto.chiave_gruppo(g), g)
    except Exception:
        pass
    out = []
    for r in rr:
        if scelte is not None and r["id"] not in scelte:
            continue
        k = r["area"]
        area = nomi.get("a:" + k) or a_mano.get(k) or auto.get(k) or "Non assegnate"
        x = _chiusa(fatti, r["id"], r["ult"])
        out.append({"i": r["id"], "t": r["titolo"], "a": area, "f": "Claude", "ms": int(r["ult"]), "x": x,
                    "att": bool(r["attesa"]) and not x, "lav": any(c in lav if segnale else _scritta_ora(c) for c in r.get("cli") or []),
                    "g": cruscotto.tipo_attesa(r), "q": r.get("azione") or "", "m": r.get("madre") or "", "mt": r.get("madre_t") or ""})
    return out


def _codex(ore, pers, fatti):
    """(voci, nota). La nota dice quando lo stato di Codex non si può verificare: mai uno zero al suo posto."""
    cx = getattr(cruscotto, "codex_daily", None)
    if not cx or pers.get("criterio") == "scelta":
        return [], ""
    rr, cop = cx.carica(ore)
    if rr is None:
        return [], "" if cop == "assente" else "Codex: stato non verificabile adesso"
    nomi, _ = _nomi_aree(pers)
    try:
        gr = cx._gruppi([r["id"] for r in rr])
    except (sqlite3.Error, OSError):
        gr = {}
    out = []
    for r in rr:
        nome = gr.get(r["id"], cx.NESSUNO)
        k = "cx_" + hashlib.md5(nome.encode()).hexdigest()[:10]
        ms, i = int(r["ult"] * 1000), "cx_" + r["id"]
        x = _chiusa(fatti, i, max(ms, int(r.get("da") or 0)))
        n = r.get("domande") or 0
        out.append({"i": i, "t": r["titolo"], "a": nomi.get("a:" + k) or nome, "f": "Codex", "ms": ms, "x": x,
                    "att": bool(r["attesa"]) and not x, "lav": bool(r.get("viva")) or r["stato"] == "lavora",
                    "g": {"approvazione": "appr", "entrambe": "appr", "risposta": "risp"}.get(r["stato"], ""),
                    "q": (f"{n} domande in Codex" if n > 1 else "Una domanda in Codex") if n else "",
                    "da": int(r.get("da") or 0), "nv": not r.get("ok"),
                    "m": "cx_" + r["madre"] if r.get("madre") else "", "mt": r.get("madre_t") or ""})
    nota = {"domande": "Codex: domande in tempo reale, approvazioni non verificabili", "domande-parziale": "Codex: domande verificate solo in parte, approvazioni non verificabili"}.get(cop, "Codex: attese non verificabili adesso" if rr else "")
    return out, nota


def ragiona(voci, calde, ora=None):
    """Stato di ogni voce, principali e figlie, principali coperte. Funzione pura: si prova senza dati veri."""
    ora = ora or time.time() * 1000
    per = {v["i"]: v for v in voci}

    def sopra(v):
        out, m = [], per.get(v["m"])
        while m is not None and m is not v and m not in out:
            out.append(m)
            m = per.get(m["m"])
        return out
    for v in voci:
        if v["m"] == v["i"]:
            v["m"] = v["mt"] = ""
        v["s"] = "aspetta" if v["att"] else "lavora" if v["lav"] and not v["x"] else "recente" if v["ms"] >= ora - calde * 3600e3 else "ferma"
        v["cop"], v["anche"], v["n"], v["sotto"] = False, [], 0, False
    for v in voci:
        m = per.get(v["m"])
        if m is not None:
            m["n"] += 1
            v["mt"] = m["t"]
            v["sotto"] = v["s"] == "recente" and not m["x"] and m["s"] != "ferma"  # fra le recenti basta la principale
        if v["s"] == "aspetta":
            for a in sopra(v):
                # in un giro (A figlia di B figlia di A) nessuna copre l'altra: meglio una casella in più che nessuna
                if a["x"] or a["s"] not in ("aspetta", "recente") or v in sopra(a):
                    continue
                a["cop"] = True
                if a["s"] == "aspetta":
                    v["anche"].append({"i": a["i"], "t": a["t"], "p": a["i"] == v["m"]})
    return voci


def dati(ore=48, calde=12, pers=None, fatti=None, codex=True):
    pers, fatti = pers or {}, fatti or {}
    ore = max(float(ore), 48, calde)
    voci = _claude(ore, pers, fatti)
    nota = ""
    if codex:
        try:
            cx, nota = _codex(ore, pers, fatti)
            voci += cx
        except Exception:  # Codex è un'aggiunta: un suo guasto non toglie l'elenco
            nota = "Codex: stato non verificabile adesso"
    ragiona(voci, calde)
    voci.sort(key=lambda v: v.get("da") or v["ms"], reverse=pers.get("ordine_vista") != "u+")
    for v in voci:
        v.pop("att"), v.pop("lav")
    return {"voci": voci, "nota": nota, "n": sum(v["s"] == "aspetta" and not v["cop"] for v in voci)}
