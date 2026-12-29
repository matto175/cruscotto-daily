"""Pagina Laboratorio: i lavori di sviluppo del registro (lab_registro.py), con il pulsante che riapre la sessione di ognuno. Solo da questo computer."""
import datetime as D, html, json, os, re

import lab_registro as L
import piattaforma

_MEMO = {}


def e(x):
    return html.escape(str(x if x is not None else ""), quote=True)


def _el(p, k):
    v = p.get(k)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _gm(x):
    m = re.fullmatch(r"[0-9]{4}-([0-9]{2})-([0-9]{2})", str(x or "")[:10])  # solo date vere: finisce nella pagina
    return f"{m[2]}/{m[1]}" if m else "?"


def sessioni():
    """{transcript: scheda della sessione nell'app}; si rileggono solo le schede cambiate."""
    cli = {}
    for f in piattaforma.trova(piattaforma.base_claude(), "claude-code-sessions", "*", "*", "local_*.json"):
        try:
            mt = os.path.getmtime(f)
            if _MEMO.get(f, (None,))[0] != mt:
                j = json.loads(piattaforma.leggi_byte(f).decode("utf-8", "replace"))
                _MEMO[f] = (mt, {"id": os.path.basename(f)[:-5], "titolo": str(j.get("title") or "senza titolo"),
                                 "arch": bool(j.get("isArchived")), "ult": j.get("lastActivityAt") or 0, "cli": j.get("cliSessionId")})
        except (OSError, ValueError, AttributeError):
            continue
        s = _MEMO[f][1]
        if s["cli"]:
            cli[s["cli"]] = s
    return cli


def comando(d):
    """Chiudi e riapri dalla pagina."""
    op, i = d.get("op"), d.get("id")
    if op not in ("chiudi", "riapri") or not isinstance(i, str) or not L.RX_ID.fullmatch(i):
        raise ValueError("comando non valido")
    with L.blocco():
        r = L.leggi()
        L.cambia_stato(r, i, "chiuso" if op == "chiudi" else "vivo")
        L.scrivi(r)
    return {"ok": True, "messaggio": "Chiuso" if op == "chiudi" else "Riaperto"}


def _attese_tue(p):
    return [x for x in _el(p, "attese") if str(x.get("chi")).strip().lower() == "tu"]


def _aperte(p):
    return [x for x in _el(p, "decisioni") if x.get("stato") == "aperta"]


def _ultimo(p):
    return max([str(x.get("data")) + "T" + str(x.get("ora") or "") for x in _el(p, "cronologia")] + [str(p.get("creato") or "")])


def _scade(x, oggi):
    try:
        g = (D.date.fromisoformat(str(x)[:10]) - oggi).days
    except ValueError:
        return ""
    return f' <span class="{"ko" if g < 0 else "gi"}">{"scaduta il" if g < 0 else "entro il"} {_gm(x)}</span>'


def _fonte(x):
    return f' <span class="can">{e(x)}</span>' if x else ""


def _corpo(p, oggi):
    o = f'<p>{e(p.get("contesto"))}</p>'
    if p.get("punto") or p.get("prossimo_passo"):
        o += '<div class="punto">' + "".join(f"<p><b>{n}:</b> {e(p[k])}</p>" for k, n in (("punto", "Punto"), ("prossimo_passo", "Prossimo passo")) if p.get(k)) + "</div>"
    li = "".join(f'<li><span class="tipo">scelta</span>{e(x.get("domanda"))}{"<br><small>Consiglio: " + e(x["consiglio"]) + "</small>" if x.get("consiglio") else ""}{_fonte("dal " + _gm(x.get("data")))}</li>' for x in _aperte(p))
    tue = _attese_tue(p)
    li += "".join(f'<li><span class="tipo at">{"tocca a te" if x in tue else "attesa"}</span>{"" if x in tue else "<b>" + e(x.get("chi")) + ":</b> "}{e(x.get("cosa"))}{_scade(x.get("entro"), oggi)}</li>' for x in _el(p, "attese"))
    if li:
        o += f'<div class="dec"><div class="lab">Da decidere e in attesa</div><ul>{li}</ul></div>'
    if isinstance(p.get("manca"), list) and p["manca"]:
        o += f'<div class="dec"><div class="lab">Che cosa manca</div><ul>{"".join(f"<li>{e(x)}</li>" for x in p["manca"])}</ul></div>'
    ch = sorted([x for x in _el(p, "decisioni") if x.get("stato") == "chiusa"], key=lambda x: str(x.get("decisa_il")), reverse=True)
    if ch:
        o += (f'<details class="al"><summary>Che cosa hai deciso ({len(ch)})</summary><ul class="de">' + "".join(
            f'<li><b>{_gm(x.get("decisa_il"))}</b> {e(x.get("domanda"))}<br>{e(x.get("risposta"))}{_fonte(x.get("fonte"))}</li>' for x in ch) + "</ul></details>")
    cr = _el(p, "cronologia")[::-1]
    if cr:
        rg = lambda x: f'<tr><td>{_gm(x.get("data"))} {e(x.get("ora") or "")}</td><td><b>{e(x.get("chi"))}</b> {e(x.get("cosa"))}{_fonte(x.get("fonte"))}</td></tr>'
        o += '<div class="cr"><div class="lab">Cronologia</div><table>' + "".join(map(rg, cr[:4])) + "</table>"
        if cr[4:]:
            o += f'<details class="al"><summary>{"Un altro passaggio" if len(cr) == 5 else "Altri " + str(len(cr) - 4) + " passaggi"}</summary><table>' + "".join(map(rg, cr[4:])) + "</table></details>"
        o += "</div>"
    if isinstance(p.get("file"), list) and p["file"]:
        o += '<details class="al"><summary>File</summary><ul class="de">' + "".join(f"<li><code>{e(x)}</code></li>" for x in p["file"]) + "</ul></details>"
    return o


def _bottone(s, primo=False):
    try:
        q = "usata il " + D.datetime.fromtimestamp(s["ult"] / 1000).strftime("%d/%m") if s["ult"] else ""
    except (TypeError, ValueError, OSError, OverflowError):
        q = ""
    return (f'<button class="apri{" primo" if primo else ""}" data-id="{e(s["id"])}" data-t="{e(s["titolo"])}">'
            f'<b>↗ {e(s["titolo"])}</b><small>{"archiviata, " if s["arch"] else ""}{q}</small></button>')


def _azioni(p, cli):
    v = []
    for x in _el(p, "sessioni"):
        s = cli.get(x.get("transcript"))
        if s and s not in v:
            v.append(s)
    v.sort(key=lambda s: s["arch"])  # le ultime che hanno scritto sono già davanti
    if not v:
        return (f'<div class="az"><span class="no">Nessuna sessione collegata.</span>'
                f'<button class="copia" data-c="laboratorio: riprendi {e(p["id"])}">Copia «riprendi» per una sessione nuova</button></div>')
    return (f'<div class="az">{_bottone(v[0], True)}</div>'
            + (f'<details class="al"><summary>Altre sessioni ({len(v) - 1})</summary><div class="az">{"".join(map(_bottone, v[1:]))}</div></details>' if v[1:] else ""))


VUOTA = """<section class="oggi"><h2>Il Laboratorio è vuoto</h2><p>Qui trovi i lavori di sviluppo che segui con Claude: a che punto sono, che cosa devi decidere e il pulsante per riaprire la sessione giusta.</p>
<p><b>Per cominciare</b>, in una sessione nuova di Claude Code scrivi per esempio:</p><p class="punto">metti nel laboratorio: uno script che rinomina le foto del cantiere per data</p>
<div class="az"><button class="copia" data-c="metti nel laboratorio: ">Copia «metti nel laboratorio»</button></div><p class="i">Claude tiene aggiornata la scheda mentre lavora. I dati restano su questo computer.</p></section>"""


def _telaio(corpo, cerca=False):
    f = '<input id="f" type="search" placeholder="Cerca un lavoro" aria-label="Cerca un lavoro">' if cerca else ""
    return f"""<!doctype html><html lang="it" data-tema="sistema"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Laboratorio</title><style>{CSS}</style></head><body>
<nav class="barra"><a class="bt" href="/">← Cruscotto</a><a class="bt on" aria-current="page" href="/laboratorio">Laboratorio</a>{f}</nav><main>{corpo}</main>
<div id="av" role="status" hidden></div><script>{JS}</script></body></html>"""


def pagina():
    try:
        r = L.leggi()
    except L.Errore as x:
        return _telaio(f'<section class="oggi"><h2>Non riesco a leggere il registro</h2><p>{e(x)}</p></section>')
    P, idee = r["progetti"], [x for x in r["idee"] if isinstance(x, dict)]
    if not P and not idee:
        return _telaio(VUOTA)
    oggi, cli = D.date.today(), sessioni()

    def voce(p):
        tue = _attese_tue(p)
        urg = any(str(x.get("entro") or "9999") <= (oggi + D.timedelta(3)).isoformat() for x in tue)
        chiuso = p.get("stato") == "chiuso"
        st = f' <small>{e(p["stato"])}</small>' if p.get("stato") in ("fermo", "pausa") else ""
        op = "".join(f'<button class="op" data-op="{o}" data-id="{e(p["id"])}">{t}</button>' for o, t in ([("riapri", "Riapri")] if p.get("stato") != "vivo" else []) + ([] if chiuso else [("chiudi", "Chiudi")]))
        return (f'<li class="t ric{"" if chiuso else " urg" if urg else " pro" if tue or _aperte(p) else ""}" id="p-{e(p["id"])}"><div class="testa"><h3>{e(p.get("nome"))}{st}</h3><div class="op3">{op}</div></div>'
                f'{_corpo(p, oggi)}{_azioni(p, cli)}</li>')

    per = lambda *s: sorted([p for p in P if p.get("stato") in s], key=_ultimo, reverse=True)
    vivi, righe = per("vivo"), []
    for p in vivi:  # una riga per lavoro: prima le date vicine, poi i lavori mossi di recente
        c = [(str(x.get("entro") or "9999"), x.get("cosa")) for x in _attese_tue(p)] + [("9999", x.get("domanda")) for x in _aperte(p)]
        if c:
            righe.append((min(c, key=lambda x: x[0]), p))
    righe.sort(key=lambda x: x[0][0])
    ogg = "".join(f'<li><a href="#p-{e(p["id"])}">{e(p.get("nome"))}</a>: {e(t)}{_scade(q, oggi) if q != "9999" else ""}</li>' for (q, t), p in righe)
    sez = lambda t, l: f'<details class="s"><summary>{t} <span>{len(l)}</span></summary><ul>{"".join(map(voce, l))}</ul></details>' if l else ""
    agg = str(r.get("aggiornato") or "")
    o = f'<p class="i">Registro aggiornato il {e("/".join(reversed(agg[:10].split("-"))))} alle {e(agg[11:16])}.</p>' if len(agg) >= 16 else ""
    o += '<section class="oggi"><h2>Oggi tocca a te</h2>' + (f"<ol>{ogg}</ol>" if ogg else "<p>Niente da decidere.</p>") + "</section>"
    o += f'<section><h2>Lavori in corso <span class="i">{len(vivi)}</span></h2>' + (f'<ul>{"".join(map(voce, vivi))}</ul>' if vivi else '<p class="i">Nessuno.</p>') + "</section>"
    o += sez("Fermi o in pausa", per("fermo", "pausa"))
    if idee:
        o += f'<details class="s"><summary>Idee <span>{len(idee)}</span></summary><ul class="de">' + "".join(f'<li>{e(x.get("testo"))}{_fonte("n. " + str(x.get("n")) + ", " + _gm(x.get("data")))}</li>' for x in idee[::-1]) + "</ul></details>"
    return _telaio(o + sez("Chiusi", per("chiuso")), True)


CSS = """:root,html[data-tema=scuro]{--bg:#1c1b19;--pan:#262522;--bd:#4a4741;--tx:#ece9e3;--tx2:#aaa59c;--or:#e8b04b;--su:#1c1b19;color-scheme:dark}
@media (prefers-color-scheme:light){html:not([data-tema=scuro]){--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--or:#8a5a00;--su:#fff;color-scheme:light}}
html[data-tema=chiaro]{--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--or:#8a5a00;--su:#fff;color-scheme:light}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,-apple-system,sans-serif}
main{max-width:900px;margin:0 auto;padding:8px 20px 80px}h2{font-size:20px;margin:0 0 10px}h3{font-size:17px;margin:0}ul{list-style:none;margin:0;padding:0}p{margin:4px 0}.i,small{color:var(--tx2);font-size:14px}
button,.bt,input{font:inherit;color:var(--tx);background:var(--pan);border:1px solid var(--bd);border-radius:8px;padding:7px 14px;min-height:40px}button{cursor:pointer}button:hover,.bt:hover{border-color:var(--tx2)}:focus-visible{outline:3px solid var(--or);outline-offset:2px}
.bt{display:inline-flex;align-items:center;text-decoration:none}.bt.on{background:var(--or);border-color:var(--or);color:var(--su);font-weight:600}
.barra{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;flex-wrap:wrap;gap:10px;padding:10px 20px;border-bottom:1px solid var(--bd)}.barra input{flex:1 1 160px;min-width:0;max-width:320px}
section,.s{margin:20px 0}.t{background:var(--pan);border:1px solid var(--bd);border-radius:10px;padding:14px 16px;margin:0 0 10px}.oggi .t{border-color:var(--or)}
.s>summary{font-size:20px;font-weight:600;cursor:pointer;margin-bottom:10px}.s>summary span{color:var(--tx2);font-weight:400}.al{margin-top:8px;color:var(--tx2)}.al summary{cursor:pointer}.al ol{margin:6px 0;padding-left:28px;color:var(--tx)}
.lab{color:var(--or);font-weight:600}.al table{border-collapse:collapse;color:var(--tx);font-size:15px}.al td{vertical-align:top;padding:3px 10px 3px 0}.al td:first-child{white-space:nowrap;color:var(--tx2)}
.az{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:stretch}.apri{text-align:left;background:var(--bg)}.apri b{display:block;font-weight:600}.apri small{display:block}.primo{border-color:var(--or)}.no{align-self:center;color:var(--tx2)}
#av{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);max-width:calc(100vw - 32px);background:var(--pan);border:1px solid var(--tx2);border-radius:10px;padding:10px 16px;z-index:7}
.testa{display:flex;flex-wrap:wrap;gap:6px 12px;justify-content:space-between;align-items:flex-start}.testa h3{flex:1 1 240px}.op3{display:flex;gap:6px;align-items:center}.op3.dx{float:right;margin:0 0 6px 10px}.op{min-height:32px;padding:3px 10px;font-size:14px}.coda{color:var(--or);font-size:14px;font-weight:600}
.t{scroll-margin-top:80px}.ric{border-left:5px solid var(--bd)}.ric.pro{border-left-color:var(--or)}.ric.urg{border-left-color:var(--ko)}.punto,.dec{background:var(--bg);border-radius:6px;padding:8px 12px;margin:8px 0}.dec ul,.de{list-style:disc;padding-left:20px}.dec li,.de li{margin:5px 0;color:var(--tx)}.ul{font-size:15px}
.tipo{font-size:12px;background:var(--or);color:var(--su);border-radius:4px;padding:1px 6px;margin-right:6px}.tipo.at{background:var(--tx2)}.can{font-size:12px;color:var(--tx2);white-space:normal}.ko{color:var(--ko);font-weight:600}.gi{color:var(--or);font-weight:600}.cr{margin-top:8px}.cr table{border-collapse:collapse;font-size:15px;width:100%}.cr td{vertical-align:top;padding:4px 10px 4px 0;border-top:1px solid var(--bd)}.cr td:first-child{white-space:nowrap;color:var(--tx2)}code{overflow-wrap:anywhere;font-size:13px}
.oggi{background:var(--pan);border:2px solid var(--or);border-radius:10px;padding:14px 18px}.oggi ol{margin:0;padding-left:22px}.oggi li{margin:6px 0}a{color:inherit;font-weight:600}:root{--ko:#e08a8a}@media(prefers-color-scheme:light){html:not([data-tema=scuro]){--ko:#9b2c2c}}html[data-tema=chiaro]{--ko:#9b2c2c}html[data-tema=scuro]{--ko:#e08a8a}
@media(max-width:600px){main{padding:8px 12px 80px}.barra{position:static;padding:10px 12px}}"""

JS = r"""(function(){var R=document.documentElement,av=document.getElementById("av"),tv=0;
try{var t=localStorage.getItem("tema");if(t==="chiaro"||t==="scuro")R.dataset.tema=t;var z=parseFloat(localStorage.getItem("zoom"));if(z)document.body.style.zoom=z}catch(x){}
function dico(t,ms){av.textContent=t;av.hidden=false;clearTimeout(tv);if(ms)tv=setTimeout(function(){av.hidden=true},ms)}
function esito(r){return r.text().then(function(x){if(!r.ok)throw Error(x||"errore "+r.status);return x})}
document.addEventListener("click",function(x){var b=x.target.closest("button");if(!b)return;
if(b.classList.contains("op")){b.disabled=true;fetch("/laboratorio/comando",{method:"POST",headers:{"X-Cruscotto":"1","Content-Type":"application/json"},body:JSON.stringify({op:b.dataset.op,id:b.dataset.id})}).then(esito).then(function(t){dico(JSON.parse(t).messaggio);setTimeout(function(){location.reload()},900)}).catch(function(e){b.disabled=false;dico("Non fatto: "+e.message,9000)})}
if(b.classList.contains("apri")){dico("Apro «"+b.dataset.t+"»...");fetch("/apri?m=qui&id="+encodeURIComponent(b.dataset.id)+"&t="+encodeURIComponent(b.dataset.t),{headers:{"X-Cruscotto":"1"}}).then(esito).then(function(){dico("Aperta: "+b.dataset.t,3000)}).catch(function(e){dico("Non aperta: "+e.message,9000)})}
if(b.classList.contains("copia"))navigator.clipboard.writeText(b.dataset.c).then(function(){dico("Copiato: "+b.dataset.c,3000)},function(){prompt("Copia:",b.dataset.c)})});
var f=document.getElementById("f");if(f)f.addEventListener("input",function(){var q=f.value.toLowerCase();document.querySelectorAll("li.t").forEach(function(l){l.hidden=!!q&&l.textContent.toLowerCase().indexOf(q)<0});if(q)document.querySelectorAll("details.s").forEach(function(d){d.open=true})});
})();"""
