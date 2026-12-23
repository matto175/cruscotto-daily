"""Scadenza stimata della cache dei prompt di una sessione (zero token: legge solo il transcript locale).

La cache scade un'ora (o 5 minuti) dopo l'ultima richiesta al modello. Dal transcript
~/.claude/projects/*/<cliSessionId>.jsonl si prende l'ultima risposta con "usage": il suo orario
più la durata indicata da cache_creation (ephemeral_1h / ephemeral_5m). È una STIMA.
"""
import re, glob, time, json, os
from datetime import datetime

import piattaforma  # noqa: E402

PROGETTI = os.path.expanduser("~/.claude/projects")
_MEMO = {}   # percorso -> (mtime, risultato)
_DOVE = {}   # cliSessionId -> percorso


_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _trova(cli):
    if not isinstance(cli, str) or not _UUID.match(cli):  # niente percorsi o caratteri jolly da metadati anomali
        return None
    p = _DOVE.get(cli)
    if isinstance(p, str) and os.path.exists(p):
        return p
    if isinstance(p, float) and time.time() - p < 300:  # cercato da poco e non trovato
        return None
    hit = piattaforma.trova(PROGETTI, "*", cli + ".jsonl")
    _DOVE[cli] = hit[0] if hit else time.time()
    return hit[0] if hit else None


_PROG_T = {}  # quando è stato letto l'ultimo valore (serve solo per i vuoti)
_PROG = {}   # cliSessionId -> nome del progetto (Progetti beta di claude.ai)


def progetto(cli):
    """Nome del progetto di una sessione nata da un thread dei Progetti: lo si legge una volta dal transcript."""
    if cli in _PROG and (_PROG[cli] or time.time() - _PROG_T.get(cli, 0) < 300):  # il vuoto vale 5 minuti, poi si rilegge
        return _PROG[cli]
    p = _trova(cli)
    nome = ""
    if p:
        try:
            with piattaforma.apri_byte(p) as f:
                m = re.search(r'Project: \\"(.{1,80}?)\\" \(id: `chan_', f.read(600000).decode("utf-8", "replace"))
            nome = m.group(1) if m else ""
        except OSError:
            return ""
    if p:  # transcript non ancora presente: non si memorizza il vuoto, si riprova al prossimo giro
        _PROG[cli] = nome
        _PROG_T[cli] = time.time()
    return nome


def scadenza(cli):
    """Ritorna (scadenza_ms, durata_s) oppure (None, None)."""
    if not cli or "/" in cli:
        return None, None
    p = _trova(cli)
    if not p:
        return None, None
    try:
        mt = os.path.getmtime(p)
        if _MEMO.get(p, (None,))[0] == mt:
            return _MEMO[p][1]
        with piattaforma.apri_byte(p) as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 400_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
        ris = (None, None)
        ultimo = None
        for r in reversed(righe):
            if '"usage"' not in r:
                continue
            try:
                d = json.loads(r)
            except Exception:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            u = (d.get("message") or {}).get("usage") or {}
            cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
            h1, m5 = cc.get("ephemeral_1h_input_tokens") or 0, cc.get("ephemeral_5m_input_tokens") or 0
            letti = u.get("cache_read_input_tokens") or 0
            ts = d.get("timestamp")
            if not ts or not (h1 or m5 or letti or u.get("cache_creation_input_tokens")):
                continue  # nessuna prova di cache in questo record
            t = datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
            if ultimo is None:
                ultimo = t  # la cache si rinnova all'ultimo uso (scrittura o lettura)
            if h1 or m5:  # la durata la dice l'ultima scrittura
                durata = 3600 if h1 else 300
                ris = (int((ultimo + durata) * 1000), durata)
                break
        _MEMO[p] = (mt, ris)
        return ris
    except Exception:
        return None, None


_CTX = {}    # percorso -> (mtime, (token, modello))


def contesto(cli):
    """Token di contesto dell'ultima risposta del modello (input + cache letta + cache scritta) e modello.
    Dice quanto è piena la finestra: confrontato con la soglia di compattazione automatica. (None, "") se ignoto."""
    p = _trova(cli) if cli and "/" not in cli else None
    if not p:
        return None, ""
    try:
        mt = os.path.getmtime(p)
        if _CTX.get(p, (None,))[0] == mt:
            return _CTX[p][1]
        with piattaforma.apri_byte(p) as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 400_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
        ris = (None, "")
        for r in reversed(righe):
            if '"usage"' not in r:
                continue
            try:
                d = json.loads(r)
            except Exception:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant" or d.get("isSidechain"):
                continue
            m = d.get("message") or {}
            u = m.get("usage") or {}
            tot = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            if tot:
                ris = (tot, str(m.get("model") or ""))
                break
        _CTX[p] = (mt, ris)
        return ris
    except Exception:
        return None, ""
