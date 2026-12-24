"""Pagine del Menu con lo stesso aspetto della vista Sviluppatore (24/12/2026).

vesti(): mette testata, colori e caratteri comuni sopra le pagine che esistono già (Audio, Anello, Saggi, Manuale), senza toccarle.
consumi(), agenti(), copie(): prima erano pannelli dentro la "Pagina di prima", ora hanno una pagina propria.
"""
import html, re

import riordino

E = html.escape
TEMA = riordino.CSS[:riordino.CSS.index("*{box-sizing")]  # una sola tavolozza: se cambia lì, cambia ovunque

CSS = TEMA + """
html[data-tema]{--acc:var(--or);--ok:var(--ve);--red:var(--or);--amb:var(--or);--t1:var(--tx);--t2:var(--tx2);--bl:var(--bd);--pg:var(--pan);--sf:var(--bg);--sb:var(--pan)}
*{box-sizing:border-box}[hidden]{display:none!important}
html[data-tema] body{margin:0 auto;max-width:1500px;padding:0 16px 72px;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.sh{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:12px 0;margin:0;border:0}.sh h1{font-size:22px;font-weight:600;margin:0 auto 0 6px}
.sh nav{display:flex;flex-wrap:wrap;gap:6px}.sh a{display:inline-flex;align-items:center;min-height:40px;padding:7px 14px;border:1px solid var(--bd);border-radius:8px;background:var(--pan);color:var(--tx);text-decoration:none}
.sh a:hover{border-color:var(--tx2)}.sh a[aria-current]{background:var(--or);border-color:var(--or);color:var(--su);font-weight:600}
.spiega{max-width:80ch;margin:4px 0 18px;color:var(--tx2)}
html[data-tema] h2{font-size:17px!important;font-weight:600;margin:26px 0 12px!important;color:var(--tx);text-transform:none;letter-spacing:0;border:0;padding:0}
html[data-tema] :is(button,select,input:not([type=checkbox])){font:inherit;color:var(--tx);background:var(--pan);border:1px solid var(--bd);border-radius:8px;padding:7px 14px;min-height:40px}
html[data-tema] button{cursor:pointer}html[data-tema] button:hover:not(:disabled),html[data-tema] select:hover{border-color:var(--tx2)}button:disabled{opacity:.5;cursor:default!important}
:focus-visible{outline:3px solid var(--or)!important;outline-offset:2px}
html[data-tema] table{border-collapse:collapse;width:100%;max-width:none!important;font-size:15px!important}
html[data-tema] :is(th,td){border-bottom:1px solid var(--bd)!important;padding:8px 10px!important;text-align:left;vertical-align:top}html[data-tema] th{color:var(--tx2);font-weight:600;font-size:14px}
html[data-tema] td.n,html[data-tema] [align=right]{text-align:right;white-space:nowrap;color:var(--tx)}
.tab{overflow-x:auto}html[data-tema] :is(.nota,.nota-c){font-size:14px;color:var(--tx2);opacity:1;font-style:normal}
@media (max-width:620px){.sh h1{flex:1 0 50%}html[data-tema] :is(button,select,.sh a){min-height:44px}}
"""

# ritocchi per le pagine già esistenti: la loro vecchia intestazione sparisce, il resto prende i colori comuni
RITOCCHI = {
    "/audio": "body>header:not(.sh){display:none}html[data-tema] button{width:100%;margin:0 0 8px}html[data-tema] button.on{border:2px solid var(--or)}",
    "/anello": "body>header:not(.sh){display:block;padding:0;border:0;color:var(--tx2);font-size:14px}body>header:not(.sh)>:is(h1,a){display:none}"
               "tr.nc td{opacity:1}#albero{background:var(--pan);border-radius:10px}#albero .c{font-size:14px}",
    "/saggi.html": "body>h1,body>p:has(>a[href='/']){display:none}section{overflow-x:auto}html[data-tema] td :is(button,select){padding:5px 10px}",
    "/manuale.html": ".c>h1,.c>p:has(>a[href='/']),body>p:has(>a[href='/']){display:none}.c{max-width:none;padding:0;border:0}.sc{background:var(--pan);border-radius:10px}"
                     "html[data-tema] button[aria-pressed=true]{background:var(--or);border-color:var(--or);color:var(--su)}.us,.cp,.pie,h3{font-size:14px}",
}
SPIEGA = {
    "/audio": "Sceglie microfono e uscita audio di questo Mac. Quello in uso ha il bordo più marcato.",
    "/anello": "Quali Mac dell'ufficio sono accesi e chi può leggere le sessioni di chi. Da qui si danno e si revocano i permessi.",
    "/saggi.html": "I modelli esterni che rivedono il lavoro di Claude: che cosa stanno facendo, quanto consumano, quale modello usano.",
    "/manuale.html": "Che cosa fa ogni skill e che cosa scrivere per usarla.",
    "/consumi.html": "Quanto pesano le sessioni nel periodo scelto. Premi il nome di una sessione per vedere che cosa ha consumato.",
    "/agenti.html": "Gli aiutanti che Claude avvia da solo dentro le sessioni: quante volte, quanto durano e se finiscono bene.",
    "/copie.html": "Ogni giorno il Cruscotto salva da solo l'elenco delle tue sessioni e le tue impostazioni, il lunedì anche una copia settimanale. "
                   "Servono a ricostruire l'elenco se va perso. Contengono titoli, stato e ultima richiesta di ogni sessione, non le conversazioni. Il ripristino non è automatico.",
}
# prima che la pagina si disegni: stesso tema e stessa dimensione del testo scelti nel Menu
PRIMA = ('<script>(function(){var r=document.documentElement,g=function(k){try{return localStorage.getItem(k)}catch(e){return null}},t=g("tema"),z=parseFloat(g("zoom"));'
         'r.dataset.tema=t=="chiaro"||t=="scuro"?t:"sistema";if(z>=.7&&z<=2)r.style.zoom=z})()</script>')


def testata(qui, voci):
    nome = dict(voci).get(qui) or {"/copie.html": "Copie"}.get(qui, "Cruscotto")
    nav = "".join(f'<a href="{E(u, quote=True)}"{" aria-current=page" if u == qui else ""}>{E(n)}</a>' for u, n in voci)
    return (f'<header class="sh"><a href="/">← Cruscotto</a><h1>{E(nome)}</h1><nav aria-label="strumenti">{nav}</nav></header>'
            f'<p class="spiega">{E(SPIEGA.get(qui, ""))}</p>')


def vesti(pagina, qui, voci):
    """Aspetto comune su una pagina completa. Se la pagina non ha la forma attesa torna com'era: meglio vecchia che rotta."""
    if "</head>" not in pagina or not re.search(r"<body[^>]*>", pagina):
        return pagina
    p = pagina.replace("</head>", f"<style>{CSS}{RITOCCHI.get(qui, '')}</style>{PRIMA}</head>", 1)
    return re.sub(r"<body[^>]*>", lambda m: m[0] + testata(qui, voci), p, count=1)


def _nuova(qui, voci, corpo, css="", js=""):
    nome = dict(voci).get(qui, "Copie")
    return vesti(f'<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(nome)} | Cruscotto Daily</title>'
                 f'<style>{css}</style></head><body><main>{corpo}</main>{f"<script>{js}</script>" if js else ""}</body></html>', qui, voci)


PERIODI = [(24, "24 ore"), (48, "2 giorni"), (168, "1 settimana"), (720, "1 mese")]


def consumi(cr, righe, pers, ore, voci):
    """cr = modulo cruscotto: tabelle e radiografia sono le sue, qui cambia solo l'aspetto."""
    pers["_ore_c"] = ore
    t = cr.consumi(righe, pers).replace(" &#128300;", "").replace("<table", '<div class="tab"><table').replace("</table>", "</table></div>")
    calcolo = "in calcolo" in t
    corpo = ('<label>Periodo <select id="per">' + riordino._scelte(PERIODI, int(ore)) + '</select></label>'
             f'<div id="pcons">{t}</div>{cr.RX_HTML}')
    css = (cr.RX_CSS + "#rx{font-size:15px;padding:10px 18px 30px;box-shadow:none;visibility:hidden}#rx.on{visibility:visible}#rx h3{font-size:16px}#rx .rxh b{font-size:17px}#rx .rxn{font-size:14px}"
           "#pcons:not(.tutte) tr.oltre{display:none}#pcons table{margin:0 0 18px}#pcons .tab:first-of-type{max-width:620px}"
           "html[data-tema] .tok.rxb{border:0;background:none;padding:0;min-height:0;text-align:left;text-decoration:underline;text-underline-offset:3px;text-decoration-color:var(--tx2)}")
    js = ('document.getElementById("per").onchange=e=>location.search="?ore="+e.target.value;'
          'const tc=document.getElementById("tutte-c"),pc=document.getElementById("pcons");if(tc)tc.onclick=()=>{const t=pc.classList.toggle("tutte");tc.textContent=t?"solo le prime 10":"mostra tutte"};'
          + ("setTimeout(()=>location.reload(),8000);" if calcolo else "") + f"const ORE_P={min(float(ore), 720)};" + cr.RX_JS)
    return _nuova("/consumi.html", voci, corpo, css, js)


def agenti(cr, voci, qui=True):
    t = cr.pannello_agenti(qui)  # da un altro computer senza le parole delle descrizioni
    t = re.sub(r"(\d)\.(\d) min", r"\1,\2 min", t).replace("<table", '<div class="tab"><table').replace("</table>", "</table></div>")
    t = re.sub(r'<h3[^>]*>(.*?)</h3>', r"<h2>\1</h2>", t, count=1, flags=re.S)
    t = re.sub(r'(</div>)<p class="nota-c">(.*?)</p>', r'\1<details><summary>Come si leggono le colonne</summary><p class="nota-c">\2</p></details>', t, count=1, flags=re.S)
    css = "h2 .nota{font-weight:400;margin-left:8px}tr.gp td{color:var(--tx2)}details{margin-top:18px}summary{cursor:pointer;font-weight:600}details p{max-width:90ch}"
    return _nuova("/agenti.html", voci, t, css, "setTimeout(()=>location.reload(),8000);" if "in calcolo" in t else "")


def copie(cartella, elenco, voci):
    if not cartella:
        return _nuova("/copie.html", voci, "<p>Le copie sono spente su questo computer.</p>")
    def riga(c):
        f = f'data-f="{E(c["nome"], quote=True)}" data-tipo="{E(c["tipo"], quote=True)}"'
        return (f'<tr><td>{E(c["data"])}</td><td>{"settimanale" if c["tipo"] == "settimanali" else "giornaliera"}</td>'
                f'<td class="n">{str(c["kb"]).replace(".", ",")} KB</td><td><button {f} aria-label="Mostra nel Finder la copia del {E(c["data"], quote=True)}">Mostra nel Finder</button></td></tr>')
    corpo = (f'<p><button id="ora">Fai una copia adesso</button> <button data-f="" data-tipo="">Apri la cartella</button> <span id="msg" role="status"></span></p><p class="nota">{E(cartella)}</p>'
             + (f'<div class="tab"><table><thead><tr><th>Quando</th><th>Tipo</th><th class="n">Peso</th><th></th></tr></thead><tbody>{"".join(map(riga, elenco))}</tbody></table></div>'
                if elenco else "<p>Nessuna copia ancora.</p>"))
    js = ('const m=document.getElementById("msg"),va=(u,ok)=>fetch(u,{headers:{"X-Cruscotto":"1"}}).then(async r=>{if(!r.ok)throw Error(await r.text()||"errore "+r.status);ok()}).catch(e=>{m.textContent="Non riuscito: "+e.message});'
          'document.querySelectorAll("button[data-f]").forEach(b=>b.onclick=()=>va("/copie/apri?f="+encodeURIComponent(b.dataset.f)+"&tipo="+b.dataset.tipo,()=>{m.textContent=""}));'
          'document.getElementById("ora").onclick=()=>{m.textContent="copia in corso...";va("/copie/ora",()=>location.reload())};')
    return _nuova("/copie.html", voci, corpo, "html[data-tema] table{max-width:820px!important}html[data-tema] td{vertical-align:middle}td button{white-space:nowrap}", js)
