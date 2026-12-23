"""Domanda e bottoni di fine turno di una sessione, letti dal transcript locale (zero token, sola lettura).

A fine turno Claude compila il riquadro del prossimo passo (strumento wrap_up): domanda, uno o due bottoni, riepilogo.
Valgono solo se sono l'ultima cosa successa: un messaggio arrivato dopo significa che la domanda e' superata.
"""
import hashlib, json, os

import cache_ia

CODA = 600_000   # byte letti dal fondo del transcript
_MEMO = {}       # percorso -> ((mtime, dimensione), risultato)


def _messaggio(d):
    """True se la riga e' un messaggio arrivato alla sessione (non il risultato di uno strumento ne' una nota interna)."""
    if d.get("type") != "user" or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
        return False
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return bool(c.strip())
    return isinstance(c, list) and any(isinstance(b, dict) and b.get("type") in ("text", "image", "document") for b in c)


def _estrai(testo):
    """Dal fondo: l'ultimo wrap_up, se nessun messaggio e' arrivato dopo."""
    for l in reversed(testo.splitlines()):
        if '"type":"user"' not in l and '"type": "user"' not in l and "wrap_up" not in l:
            continue
        try:
            d = json.loads(l)
        except ValueError:   # prima riga tagliata o riga in scrittura
            continue
        if not isinstance(d, dict):
            continue
        if _messaggio(d):
            return None
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        c = (d.get("message") or {}).get("content")
        for b in reversed(c if isinstance(c, list) else []):
            if not (isinstance(b, dict) and b.get("type") == "tool_use" and str(b.get("name", "")).endswith("ccd_turn__wrap_up")):
                continue
            x = b.get("input") if isinstance(b.get("input"), dict) else {}
            ask = str(x.get("ask") or "").strip()
            az = x.get("actions")
            if isinstance(az, str):
                try:
                    az = json.loads(az)
                except ValueError:
                    az = []
            # i bottoni che sono azioni dell'app (commit, pull request...) non hanno un testo da mandare: restano nell'app
            opz = [str(a["label"]).strip()[:50] for a in (az if isinstance(az, list) else [])
                   if isinstance(a, dict) and not a.get("action") and isinstance(a.get("label"), str) and a["label"].strip()][:4]
            if not ask:
                return None
            return {"ask": ask[:300], "opzioni": opz, "recap": str(x.get("recap") or "").strip()[:400],
                    "h": hashlib.md5((str(b.get("id")) + ask).encode()).hexdigest()[:12]}
    return None


def leggi(cli):
    """cli = elenco dei cliSessionId della sessione; si usa il transcript toccato per ultimo."""
    meglio = None
    for c in cli or []:
        p = cache_ia._trova(c)
        try:
            st = os.stat(p) if p else None
        except OSError:
            st = None
        if st and (meglio is None or st.st_mtime > meglio[1].st_mtime):
            meglio = (p, st)
    if not meglio:
        return None
    p, st = meglio
    firma = (st.st_mtime, st.st_size)
    if _MEMO.get(p, (None,))[0] != firma:
        try:
            with open(p, "rb") as f:
                f.seek(max(0, st.st_size - CODA))
                testo = f.read().decode("utf-8", "replace")
            _MEMO[p] = (firma, _estrai(testo))
        except OSError:
            return None
    return _MEMO[p][1]
