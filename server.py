#!/usr/bin/env python3
"""Server locale del Cruscotto Daily (servizio launchd com.dai.cruscotto), rev0009. Zero token: legge solo i metadati dell'app.

- GET  /              pagina del cruscotto, rigenerata a ogni richiesta (?ore=, predefinita 48)
- GET  /finestre      titoli delle finestre Claude aperte (sola lettura)
- GET  /sopra         legge lo stato "sempre sopra"
- GET  /disponi?n=    /apri?id=&t=    /sopra?on=      AZIONI: richiedono l'intestazione X-Cruscotto
- POST /ordine /fatto /fissa /personalizza            AZIONI: JSON, richiedono l'intestazione X-Cruscotto
Telefono e altre reti di reti.txt: consultazione più /fatto e /fissa; le altre azioni solo da questo Mac.
Sicurezza: reti ammesse (127.x e reti.txt), Host ammesso (contro il DNS rebinding), intestazione X-Cruscotto
sulle azioni (una pagina web di un altro sito non può aggiungerla senza un permesso CORS, che qui non si dà).
"""
import glob, ipaddress, json, math, os, platform, re, socket, socketserver, subprocess, sys, threading, time, traceback, uuid


def termine_ok(v, ora):
    """Scadenza in ms: numero finito tra adesso e 30 giorni, altrimenti 2 ore."""
    try:
        t = float(v)
    except (TypeError, ValueError):
        t = float('nan')
    if not math.isfinite(t) or not (ora - 86400000 <= t <= ora + 30 * 86400000):
        return ora + 2 * 3600 * 1000
    return int(t)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # cruscotto.py sta accanto
import cruscotto  # noqa: E402
import consumi_cr  # noqa: E402
import piattaforma  # noqa: E402
import radiografia  # noqa: E402
import standard  # noqa: E402  vista Standard: pagina a sé, bloccata
import elenco  # noqa: E402  dati già ragionati per le due viste
import riordino  # noqa: E402  vista Sviluppatore: una lista sola
import strumenti  # noqa: E402  pagine del Menu con lo stesso aspetto
import bottoni  # noqa: E402
try:
    import lab_registro, lab_agenda  # noqa: E401,E402  pagina Laboratorio: facoltativa, un suo guasto non ferma il cruscotto
except Exception:
    lab_registro = lab_agenda = None

QUI = os.path.dirname(os.path.abspath(__file__))
ORDINE = os.path.join(QUI, "ordine.json")
FATTI = os.path.join(QUI, "fatti.json")
FISSATE = os.path.join(QUI, "fissate.json")
PERS = os.path.join(QUI, "personalizza.json")
ATTESE = os.path.join(QUI, "attese.json")
PROPOSTE = os.path.join(QUI, "proposte.json")  # proposte DA APPROVARE in sospeso (verde acceso)
SOPRA = os.path.join(QUI, "sopra.txt")
REGISTRO = os.path.join(QUI, "server.err.log")
PORTA = int(os.environ.get("CRUSCOTTO_PORTA", "8765"))
ID_OK = re.compile(r"^local_[0-9a-fA-F-]{8,64}$")
ID_CHIUDI = re.compile(r"^(?:local|cx)_[0-9a-fA-F-]{8,64}$")  # si chiudono anche le chat di Codex, solo nel Cruscotto
MAX_CORPO = 1_000_000
BLOCCO = threading.RLock()
AVVIO = int(time.time())


def righe_conf(nome):
    p = os.path.join(QUI, nome)
    try:
        return [l.strip() for l in piattaforma.leggi_testo(p).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        return []


def log(msg):
    try:
        with open(REGISTRO, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg.rstrip() + "\n")
    except OSError:
        pass


# --- reti ammesse: 127.0.0.0/8 sempre; in reti.txt un prefisso ("10.0.") o una rete CIDR ("10.0.0.0/16") per riga ---
def reti():
    out = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")]
    for l in righe_conf("reti.txt"):
        try:
            if "/" in l:
                out.append(ipaddress.ip_network(l, strict=False))
            else:
                ottetti = (l[:-1] if l.endswith(".") else l).split(".")
                if not 1 <= len(ottetti) <= 4 or not all(x.isdigit() and int(x) < 256 for x in ottetti):
                    raise ValueError(l)
                out.append(ipaddress.ip_network(".".join(ottetti + ["0"] * (4 - len(ottetti))) + "/" + str(8 * len(ottetti))))
        except ValueError:
            log(f"reti.txt: riga ignorata {l!r}")
    return out


# poteri dei dispositivi remoti (telefono via VPN): consultazione + fatto e fissa
APRI = threading.Lock()


class _Tutte:  # "fissate" che contiene ogni id: carica() restituisce anche vecchie e archiviate
    def __contains__(self, x):
        return True


TUTTE = _Tutte()
ORE_PAGINA = [48.0]  # periodo dell'ultima pagina servita a questo Mac: /deck.json usa lo stesso
REMOTO_AMMESSE = ("/fatto", "/fissa")  # dal telefono: come scritto nel manuale, solo fatto e fissa


def locale(ip):
    try:
        a = ipaddress.ip_address(ip)
        a = getattr(a, "ipv4_mapped", None) or a
        return a.is_loopback
    except ValueError:
        return False


def ip_ammesso(ip):
    try:
        a = ipaddress.ip_address(ip)
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
    except ValueError:
        return False
    return any(a in n for n in reti())  # reti.txt riletto a ogni richiesta: cambia senza riavvio


# --- copia di sicurezza della configurazione (cartella in backup.txt), in un thread: un NAS appeso non blocca la pagina ---
BLOCCO_BACKUP = threading.Lock()  # una copia alla volta: due salvataggi ravvicinati non si mescolano


def copia_backup():
    dest = piattaforma.cartella((righe_conf("backup.txt") or [""])[0])
    if not dest:
        return
    def lavoro():
      with BLOCCO_BACKUP:
          radice = "/".join(dest.rstrip("/").split("/")[:3])
          if dest.startswith("/Volumes/") and not os.path.ismount(radice):
              log(f"backup saltato: {radice} non montato")
              return
          try:
              os.makedirs(dest, exist_ok=True)
              for f in (ORDINE, FATTI, FISSATE, PERS, ATTESE, PROPOSTE):
                  if not os.path.exists(f):
                      continue
                  # copia semplice (lettura e scrittura) invece di shutil.copy2: sotto launchd la copia di sistema
                  # di macOS verso il NAS falliva con "Bad file descriptor"; si scrive in un file temporaneo e si rinomina
                  try:
                      with open(f, "rb") as s:
                          dati = s.read()
                      d = json.loads(dati)  # un file guasto non prende il posto della copia buona
                      if not isinstance(d, list if f in (FISSATE, ATTESE, PROPOSTE) else dict) or (f == PERS and pers_buone(d)[1]):
                          raise ValueError("contenuto inatteso")
                      tmp = os.path.join(dest, "." + os.path.basename(f) + f".{os.getpid()}.tmp")
                      with open(tmp, "wb") as d:
                          d.write(dati)
                      piattaforma.sostituisci(tmp, os.path.join(dest, os.path.basename(f)))
                  except Exception as e:
                      log(f"backup non riuscito per {os.path.basename(f)}: {e}")
          except Exception as e:
              log(f"backup non riuscito: {e}")
    threading.Thread(target=lavoro, daemon=True).start()


# campi delle preferenze: contenitore e tipo dei valori interni
PERS_TIPI = {"nomi": (dict, str), "note": (dict, str), "sposta": (dict, (str, dict)), "visti": (dict, (int, float)), "segnalate": (dict, dict),
             "aree": (list, dict), "scelte": (list, str), "evidenziate": (list, str)}


def pers_buone(d):
    """(preferenze senza i pezzi del tipo sbagliato, campi da cui si è tolto qualcosa)"""
    out, persi = {}, []
    for k, v in d.items():
        cont, dentro = PERS_TIPI.get(k, (object, None))
        if not isinstance(v, cont):
            persi.append(k)
            continue
        if cont is dict:
            b = {a: x for a, x in v.items() if isinstance(x, dentro)}
        elif cont is list:
            b = [x for x in v if isinstance(x, dentro)]
        else:
            b = v
        if b != v:
            persi.append(k)
        out[k] = b
    return out, persi


def pers_ripara(path, d):
    """Pezzi del tipo sbagliato: si riprendono dall'ultimo salvataggio buono; l'originale resta in una copia ".guasto"."""
    buone, persi = pers_buone(d)
    if not persi:
        return d
    try:
        u = leggi_json(path + ".ultimo")
        ult = pers_buone(u)[0] if isinstance(u, dict) else {}
    except (FileNotFoundError, ValueError):
        ult = {}
    for k in persi:
        if k in ult:
            a = buone.get(k)
            buone[k] = {**ult[k], **(a or {})} if isinstance(ult[k], dict) else ult[k] + [x for x in (a or []) if x not in ult[k]]
    with open(f"{path}.guasto-{time.strftime('%Y%m%d%H%M%S')}", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    scrivi(path, buone)
    log(f"{os.path.basename(path)}: corretti i campi {', '.join(persi)}")
    return buone


def leggi_json(path):
    """Contenuto JSON; FileNotFoundError se manca, ValueError se è guasto, OSError se resta bloccato (antivirus, copia)."""
    for i in range(6):
        try:
            return json.loads(piattaforma.leggi_testo(path))
        except FileNotFoundError:
            raise
        except RecursionError:
            raise ValueError("annidamento")
        except OSError:
            if i == 5:
                raise
            time.sleep(0.05)


def leggi_sicuro(path, vuoto, tipo):
    """Per chi poi riscrive il file: se il contenuto non si riesce a conoscere dà OSError, mai un vuoto che cancellerebbe i dati.
    File guasto o sparito = si riprende la copia dell'ultimo salvataggio (".ultimo")."""
    with BLOCCO:  # rientrante: lettura, recupero e scrittura non si mescolano con un altro salvataggio
        guasto = False
        try:
            d = leggi_json(path)
            if isinstance(d, tipo):
                return pers_ripara(path, d) if path == PERS else d
            guasto = True
        except FileNotFoundError:
            pass
        except ValueError:
            guasto = True
        try:
            d = leggi_json(path + ".ultimo")
            buono = isinstance(d, tipo)
        except (FileNotFoundError, ValueError):
            buono = False
        if guasto:
            via = f"{path}.guasto-{time.strftime('%Y%m%d%H%M%S')}"
            piattaforma.sostituisci(path, via, False)
            log(f"{os.path.basename(path)} guasto: messo da parte in {os.path.basename(via)}")
        if not buono:
            return vuoto
        if path == PERS:
            d = pers_buone(d)[0]
        scrivi(path, d)
        log(f"{os.path.basename(path)} ripreso dall'ultimo salvataggio")
        return d


def leggi(path, vuoto, tipo):
    """Per mostrare i dati: se il file è bloccato la pagina si apre lo stesso, senza scrivere nulla."""
    try:
        return leggi_sicuro(path, vuoto, tipo)
    except OSError as e:
        log(f"{os.path.basename(path)} non leggibile adesso: {e}")
        return vuoto


def scrivi(path, dati):
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False, indent=1)
    piattaforma.sostituisci(tmp, path)
    if os.path.dirname(path) == QUI:  # seconda copia delle preferenze, per recupera()
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dati, f, ensure_ascii=False, indent=1)
            piattaforma.sostituisci(tmp, path + ".ultimo")
        except OSError as e:
            log(f"seconda copia non scritta: {e}")


def lista_str(x, n=2000):
    return [str(v)[:300] for v in x[:n]] if isinstance(x, list) else []


def unisci(nuova, vecchia):
    """Ordine nuovo, poi gli elementi del vecchio ordine non presenti (quelli non visibili ora: filtri, periodo)."""
    return nuova + [v for v in vecchia if v not in nuova]


def pulisci_ordine(d, vecchio):
    if not isinstance(d, dict):
        raise ValueError("ordine")
    out = {"aree": unisci(lista_str(d.get("aree")), lista_str(vecchio.get("aree"))), "comm": {}, "tess": {}}
    for chiave in ("comm", "tess"):
        n, v = d.get(chiave) or {}, vecchio.get(chiave) or {}
        if not isinstance(n, dict) or not isinstance(v, dict):
            raise ValueError("ordine")
        for k in set(n) | set(v):
            out[chiave][str(k)[:300]] = unisci(lista_str(n.get(k)), lista_str(v.get(k)))
    return out


def proposte_aggiorna(lista, d):
    """op apri: nuova proposta in sospeso; op chiudi: tolta dal cruscotto con l'esito (approvata, respinta, ritirata)."""
    lista = [v for v in lista if isinstance(v, dict)]
    ora = int(time.time() * 1000)
    if d.get("op") == "apri":
        titolo = str(d.get("titolo") or "").strip()[:200]
        if not titolo:
            raise ValueError("titolo")
        voce = {"id": "p" + uuid.uuid4().hex[:12], "titolo": titolo, "testo": str(d.get("testo") or "")[:1000],
                "fonte": str(d.get("fonte") or "")[:500], "da": str(d.get("da") or "")[:100], "aperta_ms": ora, "stato": "in sospeso"}
        lista.append(voce)
        return lista, voce
    if d.get("op") == "chiudi":
        voce = next((v for v in lista if v.get("id") == d.get("id")), None)
        if not voce:
            raise ValueError("id")
        voce["stato"] = str(d.get("esito") or "chiusa")[:40]
        voce["chiusa_ms"] = ora
        return lista, voce
    raise ValueError("op")


def attese_aggiorna(lista, d):
    """Registro delle attese della Task Daily (scrive solo il server). op=apri | chiudi | rinvia."""
    op = d.get("op")
    ora = int(time.time() * 1000)
    if op == "apri":
        sid = str(d.get("sessione") or "")
        if not ID_OK.match(sid):
            raise ValueError("sessione")
        cosa = str(d.get("cosa") or "").strip()[:500]
        if not cosa:
            raise ValueError("cosa")
        termine = termine_ok(d.get("termine_ms"), ora)
        voce = {"id": "a" + uuid.uuid4().hex[:12], "sessione": sid, "titolo": str(d.get("titolo") or "")[:200], "cosa": cosa,
                "inviato_ms": ora, "termine_ms": termine, "stato": "aperta", "da": str(d.get("da") or "")[:100],
                "esito": "", "chiusa_ms": None}
        lista.append(voce)
        return lista, voce
    voce = next((v for v in lista if v.get("id") == d.get("id")), None)
    if not voce:
        raise ValueError("id")
    if op == "chiudi":
        voce.update(stato="chiusa", esito=str(d.get("esito") or "")[:500], chiusa_ms=ora)
    elif op == "rinvia":
        voce["termine_ms"] = termine_ok(d.get("termine_ms"), int(time.time() * 1000))
    else:
        raise ValueError("op")
    return lista, voce


def pers_aggiorna(p, d):
    tipo, val = d.get("tipo"), str(d.get("valore") or "").strip()
    if tipo in ("nome", "nota") and len(val) > 500:  # mai troncare in silenzio: la pagina tiene il testo in modifica
        raise ValueError("testo oltre 500 caratteri")
    val = val[:500]
    for k in ("nomi", "note", "sposta"):
        p.setdefault(k, {})
    p.setdefault("aree", [])
    if tipo == "nome":
        ch = str(d.get("chiave") or "")[:300]
        if not ch.startswith(("a:", "c:")):
            raise ValueError("chiave")
        if val:
            p["nomi"][ch] = val
        else:
            p["nomi"].pop(ch, None)
        if ch.startswith("a:m_"):  # area creata a mano: si aggiorna anche il suo nome di base
            for a in p["aree"]:
                if a.get("k") == ch[2:]:
                    a["nome"] = val or a["nome"]
    elif tipo == "nota":
        ch = str(d.get("chiave") or "")[:300]
        if not (ch.startswith("c:") or ID_OK.match(ch)):
            raise ValueError("chiave")
        if val:
            p["note"][ch] = val
        else:
            p["note"].pop(ch, None)
    elif tipo == "ordine":  # ordine scelto nella pagina: lo segue anche lo Stream Deck
        if val not in ("u-", "u+", "az", "man", "a"):
            raise ValueError("ordine")
        p["ordine_vista"] = val
    elif tipo == "criterio":  # come raggruppare: gruppi di Code o cartelle
        if val not in ("code", "cartelle", "scelta"):
            raise ValueError("criterio")
        p["criterio"] = val
    elif tipo == "scelte":  # sessioni scelte dall'utente per la vista "scelta mia"
        v = d.get("valore")
        if not isinstance(v, list) or len(v) > 2000 or not all(isinstance(x, str) and ID_OK.match(x) for x in v):
            raise ValueError("scelte")
        p["scelte"] = list(dict.fromkeys(v))
    elif tipo == "visto":  # l'utente ha aperto la tessera o la sessione: il risultato fino a quel turno è visto
        sid = str(d.get("id") or "")
        if not ID_OK.match(sid):
            raise ValueError("id")
        u = d.get("u")
        if not isinstance(u, (int, float)) or u < 0:
            raise ValueError("u")
        v = p.setdefault("visti", {})
        v[sid] = max(float(v.get(sid, 0)), float(u))
        if len(v) > 3000:  # tiene i più recenti
            p["visti"] = dict(sorted(v.items(), key=lambda kv: -kv[1])[:2000])
    elif tipo == "visti_da":  # prima attivazione: si guarda indietro di 72 ore, non oltre
        p.setdefault("visti_da", time.time() * 1000 - 72 * 3600 * 1000)
    elif tipo == "evidenzia":
        sid = str(d.get("id") or "")
        if not ID_OK.match(sid):
            raise ValueError("id")
        ev = [x for x in p.get("evidenziate", []) if x != sid]
        if d.get("on"):
            ev.append(sid)
        p["evidenziate"] = ev
    elif tipo == "segnala":  # segnalazione di una sessione di Claude (azzurro), distinta dall'evidenziazione dell'utente
        sid = str(d.get("id") or "")
        if not ID_OK.match(sid):
            raise ValueError("id")
        sg = {k: v for k, v in (p.get("segnalate") or {}).items() if k != sid and isinstance(v, dict)}
        if d.get("on"):
            sg[sid] = {"motivo": str(d.get("motivo") or "")[:200], "da": str(d.get("da") or "Claude")[:80],
                       "ms": int(time.time() * 1000)}
        p["segnalate"] = sg
    elif tipo == "area":
        if not val:
            raise ValueError("nome vuoto")
        k = "m_" + re.sub(r"[^a-z0-9]+", "_", val.lower()).strip("_")[:40] + "_" + str(int(time.time()))[-5:]
        p["aree"].append({"k": k, "nome": val})
    elif tipo == "togli_area":  # solo le aree create a mano; le sessioni spostate lì tornano al loro gruppo
        k = str(d.get("k") or "")
        if not k.startswith("m_"):
            raise ValueError("area")
        p["aree"] = [x for x in p["aree"] if x.get("k") != k]
        p["sposta"] = {i: v for i, v in (p.get("sposta") or {}).items() if (v.get("area") if isinstance(v, dict) else v) != k}
    elif tipo == "sposta":
        ident, area = str(d.get("id") or "")[:300], str(d.get("area") or "")[:80]
        if not re.match(r"^[a-z0-9_]+$", area):
            raise ValueError("area")
        if ident.startswith("c:"):
            p["sposta"][ident] = area
        elif ID_OK.match(ident):
            p["sposta"][ident] = {"area": area, "comm": str(d.get("comm") or "")[:300]}
        else:
            raise ValueError("id")
    else:
        raise ValueError("tipo")
    return p


# --- copia snella giornaliera sul NAS: pochi KB, fatta dal servizio stesso (niente launchd separato, nessuna cancellazione) ---
def cartella_copie():
    """Cartella delle copie snelle giornaliere e settimanali, da copie.txt (prima riga non commentata). Vuota = spente."""
    return piattaforma.cartella((righe_conf("copie.txt") or [""])[0])


def sigla():
    """Utente e Mac nel nome delle copie: più persone o più Mac sulla stessa cartella non si sovrascrivono."""
    u = re.sub(r"[^\w-]", "", os.environ.get("USER") or os.environ.get("USERNAME") or "utente")
    m = re.sub(r"[^\w-]", "", platform.node().split(".")[0]) or "mac"
    return f"{u}-{m}"


COPIE = ""  # letta a ogni ciclo da cartella_copie()


def copia_snella(forza=False):
    global COPIE
    COPIE = cartella_copie()
    if not COPIE:
        return None
    radice = "/".join(COPIE.split("/")[:3])
    if COPIE.startswith("/Volumes/") and not os.path.ismount(radice):
        return None
    oggi = time.strftime("%Y%m%d")
    dest = os.path.join(COPIE, "giornaliere", f"cruscotto_{oggi}_{sigla()}.json")
    sett = os.path.join(COPIE, "settimanali", f"cruscotto_{time.strftime('%G')}-S{time.strftime('%V')}_{sigla()}.json")
    lunedi = time.strftime("%u") == "1"
    if os.path.exists(dest) and not forza and (not lunedi or os.path.exists(sett)):
        return dest
    righe = cruscotto.carica(24 * 366 * 5, leggi(FISSATE, [], list), leggi(PERS, {}, dict))  # tutte le schede, anche vecchie
    campi = ("id", "titolo", "cwd", "gruppo", "area", "comm", "attesa", "azione", "stato", "ult", "turni", "archiviata")
    dati = {"generato": time.strftime("%d/%m/%Y %H:%M"), "macchina": platform.node(),
            "sessioni": [{k: r.get(k) for k in campi} for r in righe],
            "configurazione": {os.path.basename(f): leggi_sicuro(f, None, (dict, list)) for f in (ORDINE, FATTI, FISSATE, PERS, ATTESE, PROPOSTE)}}  # bloccato = errore: niente copie incomplete
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    scrivi(dest, dati)
    if lunedi:  # il lunedì anche la copia settimanale
        os.makedirs(os.path.dirname(sett), exist_ok=True)
        scrivi(sett, dati)
    return dest


def ciclo_copie():
    while True:
        try:
            copia_snella()
        except Exception:
            log("copia snella: " + traceback.format_exc())
        time.sleep(3600)


def elenco_copie():
    global COPIE
    COPIE = cartella_copie()
    out = []
    if not COPIE:
        return out
    for tipo in ("giornaliere", "settimanali"):
        d = os.path.join(COPIE, tipo)
        try:
            for f in sorted(os.listdir(d), reverse=True):
                if f.endswith(".json"):
                    p = os.path.join(d, f)
                    out.append({"tipo": tipo, "nome": f, "kb": round(os.path.getsize(p) / 1024, 1),
                                "data": time.strftime("%d/%m/%Y %H:%M", time.localtime(os.path.getmtime(p)))})
        except OSError:
            pass
    return out


_MT = {}


def ricarica_moduli():
    """Se cruscotto.py o cache_ia.py sono cambiati sul disco, li ricarica: niente riavvio del servizio."""
    import importlib
    for m in (cruscotto.cache_ia, cruscotto, elenco, standard, riordino, strumenti) + ((lab_registro, lab_agenda) if lab_agenda else ()):
        try:
            t = os.path.getmtime(m.__file__)
            if _MT.setdefault(m.__name__, t) != t:
                importlib.reload(m)
                _MT[m.__name__] = t
        except Exception:
            log("ricarica " + m.__name__ + ": " + traceback.format_exc())


def ore_calde(cookie):
    m = re.search(r"(?:^|;\s*)calde=(6|12|24|48|72|168)(?:;|$)", cookie or "")
    return int(m[1]) if m else 12


def dati_viste(ore, calde, codex):
    """Le due viste partono dagli stessi dati: stesso numero, stesse sessioni."""
    return elenco.dati(ore, calde, leggi(PERS, {}, dict), leggi(FATTI, {}, dict), codex)


def corpo_standard(codex=True):
    d = dati_viste(ORE_PAGINA[0], 12, codex)
    return standard.corpo(d["voci"], d["nota"] if "non verificabil" in d["nota"] and "approvazioni" not in d["nota"] else "")


def voci_menu():
    """(strumenti, altro) davvero presenti: un modulo che manca non lascia una voce morta."""
    c = lambda f: os.path.exists(os.path.join(QUI, f))
    st = [(u, n) for u, n, f in (("/audio", "Audio", "audio.py"), ("/anello", "Anello", "anello.py"), ("/saggi.html", "Saggi", "saggi.py")) if c(f)]
    st += [("/consumi.html", "Consumi"), ("/agenti.html", "Agenti")] + ([("/copie.html", "Copie")] if righe_conf("copie.txt") else [])
    return st, ([("/manuale.html", "Manuale")] if os.path.exists(MANUALE) else []) + [("/completa", "Pagina di prima")]


def vestita(pagina, qui, da_qui=True):
    """Aspetto comune delle pagine del Menu; un guasto qui lascia la pagina com'era."""
    try:
        ricarica_moduli()
        return strumenti.vesti(pagina, qui, barra_strumenti(da_qui))
    except Exception:
        log("strumenti: " + traceback.format_exc())
        return pagina


def barra_strumenti(da_qui=True):
    """Da un altro computer si vedono solo le pagine che da lì si aprono."""
    st, altro = voci_menu()
    if not da_qui:
        return [v for v in st if v[0] in ("/audio", "/consumi.html", "/agenti.html")]
    return st + [v for v in altro if v[0] == "/manuale.html"]


class H(BaseHTTPRequestHandler):
    def rispondi(self, codice, corpo=b"", tipo="text/plain; charset=utf-8"):
        self.send_response(codice)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # la pagina non si può incorporare in un'altra (clickjacking dei pulsanti)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def ammesso(self, azione=False):
        if not ip_ammesso(self.client_address[0]):
            self.rispondi(403, b"rete non ammessa")
            return False
        h = (self.headers.get("Host") or "").strip().lower()
        host = h[1:h.index("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0]
        try:
            qui = self.connection.getsockname()[0]  # l'indirizzo di questo computer a cui è arrivata la richiesta
            host_ok = host == "localhost" or ip_ammesso(host) or host == qui
        except Exception:
            host_ok = False
        if not host_ok:  # DNS rebinding: un nome di un altro sito che punta a 127.0.0.1
            self.rispondi(403, b"host non ammesso")
            return False
        if azione and not locale(self.client_address[0]) and urlparse(self.path).path not in REMOTO_AMMESSE:
            self.rispondi(403, b"dal telefono: solo consultazione, fatto e fissa")
            return False
        if azione:
            if self.headers.get("X-Cruscotto") != "1":
                self.rispondi(403, b"azione senza intestazione X-Cruscotto")
                return False
            orig = self.headers.get("Origin")
            if orig and urlparse(orig).netloc.lower() != (self.headers.get("Host") or "").lower():
                self.rispondi(403, b"origine non ammessa")
                return False
        return True

    def do_GET(self):
        try:
            self._get()
        except Exception:
            log(traceback.format_exc())
            try:
                self.rispondi(500, b"errore interno: vedi server.err.log")
            except Exception:
                pass

    def _get(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        azione = u.path in ("/disponi", "/apri", "/copie/apri", "/copie/ora", "/saggi/ferma", "/audio/imposta", "/audio/preset", "/anello/autorizza", "/anello/revoca") or (u.path == "/sopra" and "on" in q)
        if not self.ammesso(azione):
            return
        if u.path == "/disponi" and piattaforma.WIN:
            return self.rispondi(200, json.dumps({"errore": "non disponibile su Windows"}).encode(), "application/json")
        if u.path == "/disponi":
            n = q.get("n", ["0"])[0]
            try:
                r = subprocess.run(["osascript", "-l", "JavaScript", os.path.join(QUI, "disponi.js"), n if n.isdigit() else "0",
                                    q.get("m", ["auto"])[0] if q.get("m", ["auto"])[0] in ("auto", "principale", "colonne", "griglia") else "auto"],
                                   capture_output=True, text=True, timeout=30)
                corpo = r.stdout.strip() or json.dumps({"errore": (r.stderr.strip()[-300:] or "app Claude non aperta?")})
            except subprocess.TimeoutExpired:
                corpo = json.dumps({"errore": "tempo scaduto"})
            return self.rispondi(200, corpo.encode(), "application/json")
        if u.path == "/apri":
            sid, tit = q.get("id", [""])[0], q.get("t", [""])[0][:500]
            if not ID_OK.match(sid):
                return self.rispondi(400, b"id non valido")
            if piattaforma.WIN:
                if q.get("m", [""])[0] == "nuova":
                    return self.rispondi(409, "nuova finestra non disponibile su Windows: usa apri".encode())
                with APRI:
                    ok, msg = piattaforma.apri_sessione(sid)
                if not ok:
                    log(msg)
                return self.rispondi(200 if ok else 502, msg.encode())
            try:
                modo = "nuova" if q.get("m", [""])[0] == "nuova" else "qui"
                # titolo portato da più sessioni: la finestra non si può attribuire, si apre per ID (titolo vuoto allo script)
                # tempo totale limitato (8 s elenco + 10 s turno + 30 s script): chi chiede aspetta 50 s e non scade prima dell'esito
                omo = [None]

                def _omonime():
                    omo[0] = any(r.get("titolo") == tit and r.get("id") != sid for r in cruscotto.carica(24 * 366 * 5, TUTTE, {}))  # TUTTE: anche le archiviate
                if tit:
                    th = threading.Thread(target=_omonime, daemon=True)
                    th.start()
                    th.join(8)
                if tit and omo[0] is not False:  # omonimia, oppure elenco non letto in tempo: nel dubbio si apre per ID
                    if modo == "nuova":
                        return self.rispondi(409, "nuova finestra non aperta: più sessioni hanno questo titolo, usa apri".encode())
                    tit = ""
                if not APRI.acquire(timeout=10):  # un'apertura alla volta; l'attesa è breve, così chi chiede non scade prima dell'esito
                    return self.rispondi(503, "apertura non riuscita: un'altra apertura è in corso, riprova".encode())
                try:
                    try:
                        r = subprocess.run([os.path.join(QUI, "apri_sessione.sh"), sid, tit, modo], capture_output=True, text=True, timeout=30)
                    except subprocess.TimeoutExpired:
                        segno = os.path.join(QUI, "sopra.ripristina")
                        if os.path.exists(segno):  # lo script era nel tentativo con "sempre sopra" abbassato: lo si rimette
                            try:
                                with open(os.path.join(QUI, "sopra.txt"), "w") as f:
                                    f.write("1")
                                os.remove(segno)
                            except OSError:
                                pass
                        return self.rispondi(504, b"tempo scaduto")
                finally:
                    APRI.release()
                esito = r.stdout.strip()
                if r.returncode != 0 or not esito or esito.startswith(("nuova finestra non", "apertura non riuscita")):
                    log("apri_sessione.sh rc=%s %s" % (r.returncode, r.stderr.strip()[-300:]))
                    return self.rispondi(502, (esito if esito.startswith("nuova finestra non") else "apertura non riuscita" + (": " + esito if esito else "")).encode())
                return self.rispondi(200, esito.encode())
            except subprocess.TimeoutExpired:
                return self.rispondi(504, b"tempo scaduto")
        if u.path == "/sopra":  # ?on=1|0 imposta, senza parametro legge; la finestra propria lo applica entro 1 s
            on = q.get("on", [None])[0]
            if on in ("0", "1"):
                with open(SOPRA + ".tmp", "w") as f:  # scritto e poi rinominato: l'app non legge mai un file a metà
                    f.write(on)
                os.replace(SOPRA + ".tmp", SOPRA)
            try:
                v = open(SOPRA).read().strip()
            except OSError:
                v = "0"
            return self.rispondi(200, v.encode())
        if u.path in ("/copie", "/copie/apri", "/copie/ora"):  # sezione riservata: solo da questo Mac
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"copie: solo da questo Mac")
            if u.path == "/copie":
                return self.rispondi(200, json.dumps({"cartella": COPIE, "copie": elenco_copie()}, ensure_ascii=False).encode(), "application/json")
            if self.headers.get("X-Cruscotto") != "1":
                return self.rispondi(403, b"azione senza intestazione X-Cruscotto")
            if u.path == "/copie/ora":
                try:
                    p = copia_snella(forza=True)
                except OSError as e:
                    log(f"copia ora: {e}")
                    return self.rispondi(503, "file occupati o cartella non raggiungibile, riprova tra poco".encode())
                return self.rispondi(200 if p else 503, (p or "NAS non montato").encode())
            nome = q.get("f", [""])[0]
            tipo = q.get("tipo", ["giornaliere"])[0]
            p = os.path.join(COPIE, tipo, nome) if tipo in ("giornaliere", "settimanali") and re.match(r"^[\w.-]+\.json$", nome) else COPIE
            if not os.path.exists(p):
                return self.rispondi(404, "copia non trovata: forse è stata spostata".encode())
            return self.rispondi(204) if piattaforma.mostra(p, p == COPIE) else self.rispondi(502, b"cartella non aperta")
        if u.path == "/chi" and locale(self.client_address[0]):  # l'installatore controlla di parlare con questa installazione
            return self.rispondi(200, QUI.encode())
        if u.path == "/versione":  # cambia quando cambiano i file del cruscotto: la pagina si ricarica da sola
            v = "-".join(str(int(os.path.getmtime(os.path.join(QUI, f)))) for f in ("cruscotto.py", "server.py", "cache_ia.py"))
            dati = 0.0  # ultima modifica di schede, gruppi e preferenze
            for f in piattaforma.trova(cruscotto.BASE, "claude-code-sessions", "*", "*", "local_*.json") + [
                    os.path.join(cruscotto.BASE, "claude_desktop_config.json"), ORDINE, FATTI, FISSATE, PERS, ATTESE]:
                try:
                    dati = max(dati, os.path.getmtime(f))
                except OSError:
                    pass
            return self.rispondi(200, (v + "-" + str(AVVIO) + "|" + str(int(dati))).encode())
        if u.path == "/radiografia.json":  # analisi dei consumi a richiesta (sola lettura dei transcript)
            try:
                gr = json.loads(q.get("g", ["[]"])[0])
                if not isinstance(gr, list) or len(gr) > 60:
                    raise ValueError("gruppi")
                gr = [{"t": str(x.get("t", ""))[:120], "cli": [str(c) for c in x.get("cli", [])][:10]} for x in gr if isinstance(x, dict)]
                ore = float(q.get("ore", ["0"])[0] or 0)
                if not math.isfinite(ore) or ore < 0:
                    raise ValueError("ore")
            except Exception:
                return self.rispondi(400, b"richiesta non valida")
            rx = radiografia.radiografia(gr, min(ore, 24 * 400) or None)
            if not locale(self.client_address[0]):  # da altri dispositivi solo i totali: niente estratti delle conversazioni
                rx = dict({k: rx.get(k) for k in ("tot", "comp", "ricariche", "nturni")}, cause=[], contesto=[], gruppi=[])
            return self.rispondi(200, json.dumps(rx).encode(), "application/json")
        if u.path == "/elenco.json":  # tutte le sessioni, per l'albero di scelta
            el = [{"id": r["id"], "t": r.get("titolo", ""), "g": r.get("gruppo") or "", "u": r.get("ult", 0)}
                  for r in cruscotto.carica(min(max(int(q.get("ore", ["72"])[0]) if q.get("ore", ["72"])[0].isdigit() else 72, 1), 720),
                                            leggi(FISSATE, [], list) + list(leggi(PERS, {}, dict).get("scelte") or []), leggi(PERS, {}, dict))]  # al massimo un mese; le già scelte restano
            return self.rispondi(200, json.dumps(el, ensure_ascii=False).encode(), "application/json")
        if u.path == "/proposte.json":
            return self.rispondi(200, json.dumps(leggi(PROPOSTE, [], list), ensure_ascii=False).encode(), "application/json")
        if u.path == "/attese.json":  # registro delle attese (aperte e chiuse)
            return self.rispondi(200, json.dumps(leggi(ATTESE, [], list), ensure_ascii=False).encode(), "application/json")
        if u.path == "/stato.json":  # istantanea meccanica per la Task Daily (zero token)
            righe = cruscotto.carica(min(max(float(q.get("ore", ["48"])[0]) if q.get("ore", ["48"])[0].replace(".", "", 1).isdigit() else 48, 1), 24 * 366),
                                     leggi(FISSATE, [], list), leggi(PERS, {}, dict))
            fatti = {k: v for k, v in leggi(FATTI, {}, dict).items() if isinstance(v, (int, float))}
            for r in righe:  # stesso "fatto" della pagina: la Daily vede ciò che vede l'utente
                r["fatto"] = r["id"] in fatti and int(r["ult"]) <= fatti[r["id"]]  # stesso confronto di pagina e deck
                r["attesa_app"] = r["attesa"]
                if r["fatto"]:
                    r["attesa"] = False
            campi = ("id", "titolo", "area", "comm", "attesa", "attesa_app", "fatto", "azione", "stato", "ult", "turni", "cx", "archiviata")
            snap = {"generato_ms": int(time.time() * 1000), "sessioni": [{k: r.get(k) for k in campi} for r in righe],
                    "attese_aperte": [v for v in leggi(ATTESE, [], list) if v.get("stato") == "aperta"]}
            return self.rispondi(200, json.dumps(snap, ensure_ascii=False).encode(), "application/json")
        if u.path == "/deck.json":  # Stream Deck (schema Codex Micro): stati e ordine "prioritarie", solo da questo Mac
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"deck: solo da questo Mac")
            try:
                import deck
            except ImportError:
                return self.rispondi(404, b"modulo Stream Deck non installato su questo Mac")
            pers = leggi(PERS, {}, dict)
            # stesso insieme della pagina: stesso periodo dell'ultima pagina servita a questo Mac, stessa "scelta mia"
            fx = [x for x in leggi(FISSATE, [], list) if isinstance(x, str)]
            scelta = pers.get("criterio") == "scelta"
            sc = [x for x in (pers.get("scelte") or []) if isinstance(x, str)]
            righe = cruscotto.carica(max(ORE_PAGINA[0], 12), fx + (sc if scelta else []), pers)
            if scelta:
                righe = [r for r in righe if r["id"] in set(sc)]
            fatti = {k: v for k, v in leggi(FATTI, {}, dict).items() if isinstance(v, (int, float))}
            return self.rispondi(200, json.dumps({"generato_ms": int(time.time() * 1000),
                                                  "sessioni": deck.stato(righe, pers, fatti, cruscotto.tipo_attesa)},
                                                 ensure_ascii=False).encode(), "application/json")
        if u.path == "/saggi/ferma":  # ferma un lancio dei saggi: solo da questo Mac, solo con l'intestazione del cruscotto
            if not locale(self.client_address[0]) or self.headers.get("X-Cruscotto") != "1":
                return self.rispondi(403, b"ferma: solo dal cruscotto su questo Mac")
            import saggi
            pid = q.get("pid", [""])[0]
            esito = saggi.ferma(pid) if pid.isdigit() else None
            return self.rispondi(200 if esito else 404, (esito or "nessun saggio al lavoro con questo numero").encode())
        if u.path == "/modelli.json" and cruscotto.MODELLI:  # pannello Modelli della pagina Saggi
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"modelli: solo da questo Mac")
            import modelli
            return self.rispondi(200, json.dumps(modelli.stato(), ensure_ascii=False).encode(), "application/json")
        if u.path == "/manuale.html":  # manualetto delle skill (file rigenerato da manuale/genera.py), solo da questo Mac
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"manuale: solo da questo Mac")
            try:
                with open(MANUALE, encoding="utf-8") as f:
                    t = f.read()
            except OSError:
                return self.rispondi(404, "manualetto non ancora generato: python3 manuale/genera.py --uscita manuale/manuale.html".encode(), "text/plain; charset=utf-8")
            return self.rispondi(200, piattaforma.adatta(vestita(t.replace('<h1>', '<p><a href="/" style="color:inherit">&larr; cruscotto</a></p><h1>', 1), u.path)).encode(), "text/html; charset=utf-8")
        if u.path == "/saggi.html":  # pagina Saggi (dal menu del cruscotto), solo da questo Mac
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"saggi: solo da questo Mac")
            return self.rispondi(200, piattaforma.adatta(vestita(cruscotto.pagina_saggi(), u.path)).encode(), "text/html; charset=utf-8")
        if u.path == "/saggi":  # pannello Saggi: cosa fanno Codex e Antigravity (solo da questo Mac: mostra nomi di cartelle)
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"saggi: solo da questo Mac")
            try:
                import saggi
                corpo = json.dumps(saggi.stato(), ensure_ascii=False)
            except Exception as e:
                corpo = json.dumps({"errore": str(e)[:200]})
            return self.rispondi(200, corpo.encode(), "application/json")
        if u.path == "/finestre" and piattaforma.WIN:
            return self.rispondi(200, b"[]", "application/json")
        if u.path == "/finestre":  # titoli delle finestre Claude aperte (indipendente dalla lingua del menu)
            try:
                r = subprocess.run(["osascript", "-l", "JavaScript", "-e",
                                    "var p=Application('System Events').processes.byName('Claude');var n=[];"
                                    "try{p.windows().forEach(function(w){try{var t=w.name();if(t)n.push(t)}catch(e){}})}catch(e){}"
                                    "JSON.stringify(n)"], capture_output=True, text=True, timeout=15)
                nomi = json.loads(r.stdout.strip() or "[]")
            except Exception:
                nomi = []
            return self.rispondi(200, json.dumps(nomi).encode(), "application/json")
        if u.path in ("/anello", "/anello.json", "/anello/autorizza", "/anello/revoca", "/anello/progetti"):  # pannello Anello (anello.py)
            try:
                import anello
            except ImportError:
                return self.rispondi(404, b"pannello Anello non installato su questo Mac")
            if not locale(self.client_address[0]):  # vista amministrativa: progetti, permessi e registro solo da questo Mac
                return self.rispondi(403, b"Anello: solo da questo Mac")
            if u.path == "/anello":
                return self.rispondi(200, vestita(anello.pagina(), u.path).encode(), "text/html; charset=utf-8")
            if u.path == "/anello.json":
                return self.rispondi(200, anello.stato_json().encode(), "application/json")
            v = lambda k: q.get(k, [""])[0][:300]
            if u.path == "/anello/progetti":
                ok, t = anello.progetti_json(v("s"))
                return self.rispondi(200 if ok else 400, t.encode(), "application/json" if ok else "text/plain; charset=utf-8")
            if u.path == "/anello/autorizza" and len(q.get("x", [""])[0]) > 6000:  # mai troncare: la selezione autorizzata deve essere quella dell'anteprima
                return self.rispondi(400, "selezione troppo lunga: autorizza in più volte".encode())
            ok, msg = (anello.autorizza(v("l"), v("s"), v("p"), v("g"), q.get("x", [""])[0]) if u.path == "/anello/autorizza"
                       else anello.revoca(v("id")))
            return self.rispondi(200 if ok else 400, (msg or "fatto").encode())
        if u.path in ("/audio", "/audio.json", "/audio/imposta", "/audio/preset"):  # pannello audio (audio.py)
            try:
                import audio
            except ImportError:
                return self.rispondi(404, b"pannello audio non installato su questo Mac")
            if u.path == "/audio":
                return self.rispondi(200, vestita(audio.pagina(), u.path, locale(self.client_address[0])).encode(), "text/html; charset=utf-8")
            if u.path == "/audio.json":
                return self.rispondi(200, audio.stato_json().encode(), "application/json")
            n = q.get("n", [""])[0][:200]
            ok, msg = audio.imposta(q.get("t", [""])[0], n) if u.path == "/audio/imposta" else audio.applica_preset(n)
            return self.rispondi(200 if ok else 400, (msg or "fatto").encode())
        if u.path == "/vista":  # interruttore Standard / Sviluppatore: la scelta resta su questo dispositivo
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", "vista=%s; Max-Age=31536000; Path=/; SameSite=Lax; HttpOnly" % ("svil" if q.get("v", [""])[0] == "svil" else "std"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if u.path == "/standard/corpo":
            ricarica_moduli()
            return self.rispondi(200, corpo_standard(locale(self.client_address[0])).encode(), "text/html; charset=utf-8")
        if u.path == "/riordino.json":
            ricarica_moduli()
            d = dati_viste(self.periodo(q), ore_calde(self.headers.get("Cookie")), locale(self.client_address[0]))
            return self.rispondi(200, json.dumps(d, ensure_ascii=False).encode(), "application/json")
        if u.path in ("/consumi.html", "/agenti.html", "/copie.html"):  # prima erano pannelli della pagina di prima
            ricarica_moduli()
            voci = barra_strumenti(locale(self.client_address[0]))
            if u.path == "/copie.html":
                if not locale(self.client_address[0]):
                    return self.rispondi(403, b"copie: solo da questo Mac")
                el = elenco_copie()
                t = strumenti.copie(COPIE, el, voci)
            elif u.path == "/agenti.html":
                t = strumenti.agenti(cruscotto, voci, locale(self.client_address[0]))
            else:
                ore, pers = self.periodo(q, segui=False), leggi(PERS, {}, dict)  # guardare i consumi non cambia il periodo del Cruscotto
                pers["_locale"] = locale(self.client_address[0])
                pers["_consumi"] = consumi_cr.per_sessione(ore) if consumi_cr.pronto() else None
                t = strumenti.consumi(cruscotto, cruscotto.carica(max(ore, 12), leggi(FISSATE, [], list), pers), pers, ore, voci)
            return self.rispondi(200, piattaforma.adatta(t).encode(), "text/html; charset=utf-8")
        if u.path == "/laboratorio" and lab_agenda:
            if not locale(self.client_address[0]):
                return self.rispondi(403, "laboratorio: solo da questo computer".encode())
            ricarica_moduli()
            return self.rispondi(200, piattaforma.adatta(lab_agenda.pagina()).encode(), "text/html; charset=utf-8")
        if u.path == "/completa":  # la pagina Sviluppatore di prima: consumi, agenti, copie, aree e impostazioni rare
            ricarica_moduli()
            return self.vista_completa(q)
        if u.path != "/":
            return self.rispondi(404, b"non trovato")
        ricarica_moduli()
        if not re.search(r"(?:^|;\s*)vista=svil(?:;|$)", self.headers.get("Cookie") or ""):
            return self.vista_standard()
        try:
            return self.vista_sviluppatore(q)
        except (BrokenPipeError, ConnectionResetError):
            raise
        except Exception:  # una novità rotta non deve lasciare senza cruscotto
            log("vista Sviluppatore: " + traceback.format_exc())
            return self.vista_standard("La vista Sviluppatore ha un errore: intanto ecco la Standard.")

    def vista_standard(self, avviso=""):
        try:
            c = corpo_standard(locale(self.client_address[0]))
        except Exception:
            log("vista Standard: " + traceback.format_exc())
            c, avviso = "", "Non riesco a leggere le sessioni: riprovo da solo ogni 15 secondi."
        self.rispondi(200, piattaforma.adatta(standard.pagina(c, avviso)).encode(), "text/html; charset=utf-8")

    def periodo(self, q, segui=True):
        """Ore richieste nella pagina; il deck e la Standard seguono l'ultima scelta fatta su questo Mac."""
        try:
            ore = float(q["ore"][0]) if "ore" in q else max(ORE_PAGINA[0], 48.0)
            if not math.isfinite(ore):
                raise ValueError
            ore = min(max(ore, 1), 24 * 366)
        except ValueError:
            ore = 48.0
        if segui and locale(self.client_address[0]) and self.headers.get("X-Sfondo") != "1":  # i controlli periodici delle schede in sottofondo non contano
            ORE_PAGINA[0] = ore  # il deck segue il periodo dell'ultima pagina vista su questo Mac
        return ore

    def vista_sviluppatore(self, q):
        ore, calde = max(self.periodo(q), 48), ore_calde(self.headers.get("Cookie"))
        qui = locale(self.client_address[0])
        st, altro = voci_menu() if qui else ([], [])
        self.rispondi(200, riordino.pagina(dati_viste(ore, calde, qui), ore, calde, st, altro, laboratorio=bool(qui and lab_agenda)).encode(), "text/html; charset=utf-8")

    def vista_completa(self, q):
        ore = self.periodo(q)
        fx = leggi(FISSATE, [], list)
        incerto = False
        try:
            pers = leggi_sicuro(PERS, {}, dict)
        except OSError:
            pers, incerto = {"visti_da": time.time() * 1000}, True  # la pagina si apre, ma non deve salvare da sola
        if "visti_da" not in pers:
            try:
                with BLOCCO:
                    p = leggi_sicuro(PERS, {}, dict)
                    if "visti_da" not in p:
                        scrivi(PERS, pers_aggiorna(p, {"tipo": "visti_da"}))
            except OSError as e:
                log(f"visti_da: {e}")
            pers = leggi(PERS, {}, dict)
        try:  # preferenze già guaste: si ripuliscono in lettura invece di bloccare la pagina
            ordine = pulisci_ordine(leggi(ORDINE, {}, dict), {})
        except (ValueError, TypeError):
            log("ordine.json non valido: ignorato")
            ordine = {}
        fx = [x for x in fx if isinstance(x, str)]
        fatti = {k: v for k, v in leggi(FATTI, {}, dict).items() if isinstance(v, (int, float))}
        for k in ("nomi", "note", "sposta"):
            if not isinstance(pers.get(k, {}), dict):
                pers[k] = {}
        if not isinstance(pers.get("aree", []), list):
            pers["aree"] = []
        pers["_attese"] = [v for v in leggi(ATTESE, [], list) if isinstance(v, dict) and v.get("stato") == "aperta"]
        pers["_incerto"] = incerto
        pers["_locale"] = locale(self.client_address[0])
        pers["_consumi"] = consumi_cr.per_sessione(ore) if consumi_cr.pronto() else None  # stesso periodo della pagina, max 30 giorni
        fc = list(fx) + (list(pers.get("scelte") or []) if pers.get("criterio") == "scelta" else [])  # le scelte si caricano anche se vecchie
        calde = ore_calde(self.headers.get("Cookie"))  # ore della fascia In corso, scelte nella pagina; il deck resta a 12
        corpo = piattaforma.adatta(cruscotto.pagina(cruscotto.carica(max(ore, calde, 12), fc, pers), ore, ordine, live=True,
                                                    calde=calde, fatti=fatti, fissate=fx, pers=pers))
        # si arriva dal Menu: il pannello chiesto (#cons, #agm, #cop) si apre da solo, e in cima c'è il ritorno
        torna = '<p style="margin:10px 0 0"><a href="/" style="color:inherit;font-weight:600">&larr; torna al Cruscotto</a></p>'
        corpo = re.sub(r"(<body[^>]*>)", lambda m: m[1] + torna, corpo, count=1)
        corpo = corpo.replace("</body>", '<script>(function(){const b=document.getElementById(location.hash.slice(1));if(b&&/^(cons|agm|cop)$/.test(b.id))setTimeout(()=>b.click(),50);})();</script></body>').encode()
        self.rispondi(200, corpo, "text/html; charset=utf-8")

    def do_POST(self):
        try:
            self._post()
        except Exception:
            log(traceback.format_exc())
            try:
                self.rispondi(500, b"errore interno")
            except Exception:
                pass

    def _post(self):
        if self.path == "/deck/risposta":  # registro delle risposte preparate dal deck: solo da questo Mac, con intestazione
            if not locale(self.client_address[0]):
                return self.rispondi(403, b"deck: solo da questo Mac")
            if not self.ammesso(azione=True):  # stessi controlli degli altri POST (Host, Origin, intestazione)
                return
            try:
                import deck
            except ImportError:
                return self.rispondi(404, b"modulo Stream Deck non installato su questo Mac")
            try:
                n = int(self.headers.get("Content-Length", 0) or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= MAX_CORPO:
                return self.rispondi(413, b"corpo non valido")
            try:  # corpo letto e controllato prima del blocco: una trasmissione lenta non ferma "fissa" e "fatto"
                dati = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(dati, dict) or not ID_OK.match(str(dati.get("id", ""))):
                    raise ValueError("id")
            except (ValueError, TypeError):
                return self.rispondi(400, b"dati non validi")
            with BLOCCO:
                voce = deck.registra_risposta(os.path.join(QUI, "deck_risposte.json"), dati)
            return self.rispondi(200, json.dumps(voce, ensure_ascii=False).encode(), "application/json")
        if cruscotto.MODELLI and self.path in ("/modelli/imposta", "/modelli/ignora", "/modelli/controlla"):  # solo da questo Mac, con intestazione
            if not self.ammesso(azione=True):  # fuori da REMOTO_AMMESSE: le altre reti sono respinte qui
                return
            import modelli
            try:
                n = int(self.headers.get("Content-Length", 0) or 0)
                if not 0 <= n <= 2000:
                    return self.rispondi(413, b"corpo non valido")
                dati = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(dati, dict):
                    raise ValueError("oggetto atteso")
                if self.path == "/modelli/controlla":
                    modelli.controlla()
                elif self.path == "/modelli/ignora":
                    modelli.ignora(str(dati.get("fornitore")), str(dati.get("modello")))
                else:
                    modelli.imposta(str(dati.get("ruolo")), str(dati.get("modello")), str(dati.get("impegno")), dati.get("rev"))
            except modelli.Superata:
                return self.rispondi(409, "scelta superata: il file è cambiato, ricontrolla e riprova".encode())
            except (ValueError, TypeError) as e:
                return self.rispondi(400, f"dati non validi: {e}".encode())
            return self.rispondi(204)
        if self.path == "/laboratorio/comando" and lab_agenda:  # chiudi e riapri: solo da questo computer, con intestazione
            if not self.ammesso(azione=True):  # fuori da REMOTO_AMMESSE: le altre reti sono respinte qui
                return
            try:
                n = int(self.headers.get("Content-Length", 0) or 0)
                if not 0 <= n <= 2000:
                    return self.rispondi(413, b"corpo non valido")
                dati = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(dati, dict):
                    raise ValueError("oggetto atteso")
                return self.rispondi(200, json.dumps(lab_agenda.comando(dati), ensure_ascii=False).encode(), "application/json")
            except (ValueError, lab_registro.Errore) as x:
                return self.rispondi(400, str(x).encode())
        if self.path not in ("/ordine", "/fatto", "/fissa", "/personalizza", "/attese", "/proposte"):
            return self.rispondi(404, b"non trovato")
        if not self.ammesso(azione=True):
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_CORPO:
            return self.rispondi(413, b"corpo non valido")
        try:
            dati = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(dati, dict):
                raise ValueError("oggetto atteso")
            with BLOCCO:  # leggi-modifica-scrivi senza perdere modifiche contemporanee
                if self.path == "/fissa":  # {id, on}
                    sid = str(dati.get("id", ""))
                    if not ID_OK.match(sid):
                        raise ValueError("id")
                    f = [x for x in leggi_sicuro(FISSATE, [], list) if x != sid]
                    if dati.get("on"):
                        f.insert(0, sid)
                    scrivi(FISSATE, f)
                elif self.path == "/fatto":  # {id, ult} segna chiusa; {id, ult: null} riapre
                    sid = str(dati.get("id", ""))
                    if not ID_CHIUDI.match(sid):
                        raise ValueError("id")
                    f = leggi_sicuro(FATTI, {}, dict)
                    ult = dati.get("ult")
                    if ult is not None:
                        ult = float(ult)
                        if not math.isfinite(ult):
                            raise ValueError("ult")
                        f[sid] = ult
                    else:
                        f.pop(sid, None)
                    scrivi(FATTI, f)
                elif self.path == "/ordine":
                    scrivi(ORDINE, pulisci_ordine(dati, leggi_sicuro(ORDINE, {}, dict)))
                elif self.path == "/proposte":
                    lista, voce = proposte_aggiorna(leggi_sicuro(PROPOSTE, [], list), dati)
                    scrivi(PROPOSTE, lista)
                    copia_backup()
                    return self.rispondi(200, json.dumps(voce, ensure_ascii=False).encode(), "application/json")
                elif self.path == "/attese":
                    lista, voce = attese_aggiorna(leggi_sicuro(ATTESE, [], list), dati)
                    scrivi(ATTESE, lista)
                    copia_backup()
                    return self.rispondi(200, json.dumps(voce, ensure_ascii=False).encode(), "application/json")
                else:
                    scrivi(PERS, pers_aggiorna(leggi_sicuro(PERS, {}, dict), dati))
        except (ValueError, TypeError) as e:
            return self.rispondi(400, f"dati non validi: {e}".encode())
        except OSError as e:
            log(f"salvataggio: {e}")
            return self.rispondi(503, "salvataggio non riuscito, riprova tra poco".encode())
        copia_backup()
        self.rispondi(204)

    def log_message(self, *a):
        pass


MANUALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manuale", "manuale.html")


class Server(ThreadingHTTPServer):
    # Windows: SO_REUSEADDR lascerebbe due programmi sulla stessa porta; si chiede invece l'uso esclusivo
    allow_reuse_address = not piattaforma.WIN

    def server_bind(self):
        if piattaforma.WIN:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # senza la ricerca DNS del nome, che su Windows può durare secondi
        self.server_name, self.server_port = self.server_address[:2]


class ServerV6(Server):
    address_family = socket.AF_INET6


def ascolta_locale(classe, ip):
    """Tiene un indirizzo locale: un altro programma in ascolto su "tutti gli indirizzi" della stessa porta
    prenderebbe le richieste al posto del cruscotto (28/11/2026 su 127.0.0.1, 15/12/2026 su ::1, cioè "localhost")."""
    try:
        s = classe((ip, PORTA), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
    except OSError as e:
        log(f"{ip}:{PORTA} occupata da un altro programma: {e}")


if __name__ == "__main__":
    if os.environ.get("CRUSCOTTO_AVVIO") == "windows":  # se il programma di avvio si ferma, si ferma anche il server
        threading.Thread(target=lambda: (os.read(0, 1), os._exit(0)), daemon=True).start()
    threading.Thread(target=ciclo_copie, daemon=True).start()
    try:
        if cruscotto.MODELLI:
            import modelli
            threading.Thread(target=modelli.ciclo, args=(log,), daemon=True).start()  # avviso dei modelli nuovi, una volta al giorno
    except Exception:
        log("modelli: " + traceback.format_exc())
    consumi_cr.avvia()  # consumi di token di oggi, letti dai transcript ogni 2 minuti
    H.timeout = 30  # una connessione che non manda nulla non tiene occupato un thread per sempre
    ascolta_locale(ServerV6, "::1")
    if piattaforma.WIN and righe_conf("reti.txt"):
        # uso esclusivo: un solo socket per tutti gli indirizzi (127.0.0.1 e 0.0.0.0 insieme su Windows non si possono tenere)
        try:
            Server(("0.0.0.0", PORTA), H).serve_forever()
        except OSError as e:
            log(f"0.0.0.0:{PORTA} occupata da un altro programma: cruscotto visibile solo da questo PC fino al prossimo avvio: {e}")
        Server(("127.0.0.1", PORTA), H).serve_forever()
    if not righe_conf("reti.txt"):  # nessun'altra rete ammessa: si ascolta solo su questo Mac
        srv = Server(("127.0.0.1", PORTA), H)
        srv.serve_forever()
    ascolta_locale(Server, "127.0.0.1")
    avvisato = False
    while True:  # porta presa da un altro programma: il cruscotto resta vivo su questo Mac e riprova per il telefono
        try:
            srv = Server(("0.0.0.0", PORTA), H)
            break
        except OSError as e:
            if not avvisato:
                log(f"0.0.0.0:{PORTA} occupata da un altro programma, riprovo ogni 10 s: {e}")
                avvisato = True
            time.sleep(10)
    srv.serve_forever()
