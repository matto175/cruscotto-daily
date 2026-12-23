"""Vista Standard del Cruscotto Daily. BLOCCATA.

Regola: la Standard resta uguale per tutti a ogni aggiornamento; le novità vanno solo in Sviluppatore (cruscotto.py).
Per questo è una pagina a sé: grafica e codice suoi, nessuna parte presa dalla pagina Sviluppatore, che può cambiare o
rompersi senza toccarla. Se l'aspetto cambia, prova_standard.py si ferma: si sblocca solo con l'ok del responsabile.

Contratto dei dati: voci con id, titolo, tipo ("appr" | "risp" | altro), ms, domanda, opzioni. Ogni campo può mancare.
"""
import html

E = html.escape


def _apri(v, testo, classe):
    i, t = E(str(v.get("id") or ""), quote=True), E(str(v.get("titolo") or ""), quote=True)
    return f'<a class="{classe}" href="claude://claude.ai/epitaxy/{i}" data-id="{i}" data-t="{t}" data-u="{int(v.get("ms") or 0)}">{testo}</a>'


def corpo(attese, lavoro):
    """Il contenuto che si aggiorna da solo."""
    n = len(attese)
    h = [f'<p class="n"><b>{n}</b> {"aspetta te" if n == 1 else "aspettano te"}</p>']
    if not attese:
        h.append('<p class="vuoto">Nessuno ti aspetta.</p>')
    h.append('<div class="g">')
    for v in attese:
        tit = E(str(v.get("titolo") or "Senza titolo"))
        tipo = v.get("tipo") if v.get("tipo") in ("appr", "risp") else "fare"
        opz = [str(o) for o in (v.get("opzioni") or [])][:2] or ["Apri"]
        h.append(f'<article class="{tipo}"><span class="q" data-ms="{int(v.get("ms") or 0)}"></span><h2>{_apri(v, tit, "tit")}</h2>'
                 f'<p>{E(str(v.get("domanda") or ""))}</p><div class="b">{"".join(_apri(v, E(o), "bt") for o in opz)}</div></article>')
    h.append("</div>")
    if lavoro:
        h.append(f'<h3>Claude sta lavorando &middot; {len(lavoro)}</h3><div class="g">'
                 + "".join(f'<article class="lav"><h2>{_apri(v, E(str(v.get("titolo") or "Senza titolo")), "tit")}</h2></article>' for v in lavoro)
                 + "</div>")
    return "".join(h)


CSS = """
:root{--bg:#1c1b19;--pan:#262522;--bd:#4a4741;--tx:#ece9e3;--tx2:#aaa59c;--gi:#f2cd3c;--ve:#5fe04a;--or:#e8b04b;--ro:#f0705c}
@media (prefers-color-scheme:light){:root{--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--gi:#c79a00;--ve:#2f9e1f;--or:#8a5a00;--ro:#b8321f}}
*{box-sizing:border-box}body{margin:0 auto;max-width:1500px;padding:0 16px 40px;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.sw{position:sticky;top:0;z-index:2;display:flex;justify-content:flex-end;background:var(--bg);padding:12px 0 8px}
.sw a{font-size:14px;padding:9px 14px;border:1px solid var(--bd);color:var(--tx2);background:var(--pan);text-decoration:none}
.sw a:first-child{border-radius:8px 0 0 8px;border-right:0}.sw a:last-child{border-radius:0 8px 8px 0}.sw a.on{background:#e8b04b;border-color:#e8b04b;color:#1c1b19;font-weight:600}
.n{font-size:19px;font-weight:600;margin:0 0 14px}.n b{font-size:32px;color:var(--or);margin-right:4px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr));gap:14px}
article{display:flex;flex-direction:column;min-width:0;background:var(--pan);border:2px solid var(--bd);border-radius:10px;padding:14px 16px}
.risp{border-color:var(--gi)}.appr{border-color:var(--ve)}.lav{padding:11px 16px}
.q{font-size:14px;font-weight:600;color:var(--tx2)}.q1{color:var(--or)}.q4{color:var(--ro)}
h2{margin:4px 0 6px;font-size:19px;line-height:1.3;overflow-wrap:anywhere}.lav h2{margin:0;font-size:16px;font-weight:500}
h3{margin:26px 0 10px;font-size:16px;color:var(--tx2)}.tit{color:inherit;text-decoration:none}.tit:hover{text-decoration:underline}
article p{margin:0 0 14px;overflow-wrap:anywhere;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;overflow:hidden}
.b{margin-top:auto;display:flex;flex-wrap:wrap;gap:8px}
.bt{flex:1 1 auto;min-height:44px;display:flex;align-items:center;justify-content:center;text-align:center;padding:6px 12px;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--tx);text-decoration:none;font-size:15px;font-weight:600}
.bt:hover{border-color:var(--tx2)}a:focus-visible{outline:3px solid var(--or);outline-offset:2px}.vuoto{font-size:18px;color:var(--tx2);padding:24px 0}
#av{position:fixed;left:16px;right:16px;bottom:16px;max-width:520px;margin:auto;padding:12px 16px;border-radius:8px;background:var(--tx);color:var(--bg);font-weight:600}#av[hidden]{display:none}
.avv{border:1px solid var(--or);border-radius:8px;padding:10px 14px;margin:0 0 14px}
"""

JS = """
const C=document.getElementById("c"),A=document.getElementById("av");let chiudi=0;
function avviso(t,ms){A.textContent=t;A.hidden=false;clearTimeout(chiudi);if(ms)chiudi=setTimeout(()=>A.hidden=true,ms);}
function tempi(){C.querySelectorAll(".q").forEach(q=>{const ms=+q.dataset.ms,m=Math.max(0,(Date.now()-ms)/60000);
q.textContent=ms?"\\u23F3 "+(m<60?Math.round(m)+" min":m<1440?Math.floor(m/60)+" h":Math.floor(m/1440)+" g"):"";
q.classList.toggle("q1",m>=60&&m<240);q.classList.toggle("q4",m>=240);});}
C.addEventListener("click",e=>{const a=e.target.closest("a[data-id]");if(!a)return;e.preventDefault();avviso("Apro la sessione...");
fetch("/apri?m=qui&id="+encodeURIComponent(a.dataset.id)+"&t="+encodeURIComponent(a.dataset.t),{headers:{"X-Cruscotto":"1"}})
.then(async r=>{const t=await r.text();avviso(r.ok?"Sessione aperta":"Non aperta: "+t,r.ok?3000:9000);
if(r.ok)fetch("/personalizza",{method:"POST",headers:{"X-Cruscotto":"1","Content-Type":"application/json"},body:JSON.stringify({tipo:"visto",id:a.dataset.id,u:+a.dataset.u})}).catch(()=>{});})
.catch(()=>avviso("Il cruscotto non risponde",9000));});
let ultimo=C.innerHTML,giu=false;
function aggiorna(){fetch("/standard/corpo",{headers:{"X-Sfondo":"1"}}).then(r=>{if(!r.ok)throw 0;return r.text();}).then(h=>{if(giu){giu=false;A.hidden=true;}
if(h!==ultimo){ultimo=h;C.innerHTML=h;tempi();}}).catch(()=>{giu=true;avviso("Dati non aggiornati: riprovo da solo");});}
tempi();setInterval(tempi,30000);setInterval(aggiorna,15000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)aggiorna();});
"""


def pagina(contenuto, avviso=""):
    avv = f'<p class="avv">{E(avviso)}</p>' if avviso else ""
    return ('<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Cruscotto Daily</title><style>{CSS}</style></head><body>'
            '<nav class="sw" aria-label="vista"><a class="on" aria-current="page" href="/vista?v=std">Standard</a><a href="/vista?v=svil">Sviluppatore</a></nav>'
            f'{avv}<main id="c">{contenuto}</main><div id="av" role="status" hidden></div><script>{JS}</script></body></html>')
