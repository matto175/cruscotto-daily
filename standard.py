"""Vista Standard del Cruscotto Daily (20/12/2026, rifatta il 23/12/2026 su decisione di Matteo). BLOCCATA.

Regola: la Standard resta uguale per tutti a ogni aggiornamento; le novità vanno solo in Sviluppatore.
Per questo è una pagina a sé: grafica e codice suoi, nessuna parte presa dalla pagina Sviluppatore, che può cambiare o
rompersi senza toccarla. Se l'aspetto cambia, prova_standard.py si ferma: si sblocca solo con l'ok di Matteo.

Solo le caselle: commessa, titolo, da quanto aspetta, qual è la principale, Apri e Chiudi.
Contratto dei dati: voci con i (id), t (titolo), a (commessa), s ("aspetta" | "lavora" | "recente"), g ("appr" | "risp" | altro),
ms, da, mt (titolo della principale), anche (altre in attesa sopra di lei), cop e sotto (non si mostrano). Ogni campo può mancare.
"""
import html

E = html.escape
FRASI = {"appr": "Aspetta il tuo sì da ", "risp": "Aspetta una risposta da "}


def _q(x):
    return E(str(x or ""), quote=True)


def _casella(v):
    i, t, s = _q(v.get("i")), str(v.get("t") or "Senza titolo"), v.get("s")
    ms, da = int(v.get("ms") or 0), int(v.get("da") or v.get("ms") or 0)
    g = v.get("g") if v.get("g") in FRASI else "fare"
    if s == "lavora":
        st = "Sta lavorando"
    else:
        st = f'{FRASI.get(g, "Da guardare, ferma da ") if s == "aspetta" else "Ferma da "}<span class="q" data-ms="{da}"></span>'
    h = [f'<article class="{"aspetta " + g if s == "aspetta" else ""}"><small>{E(str(v.get("a") or ""))}</small><h2>{E(t)}</h2><p class="st">{st}</p>']
    if v.get("mt"):
        h.append(f'<p class="leg">&#8627; Principale: <b>{E(str(v["mt"]))}</b></p>')
    for a in (v.get("anche") or []) if s == "aspetta" else []:
        nome = "la principale" if a.get("p") else E(str(a.get("t") or ""))
        h.append(f'<p class="leg an">Aspetta anche {nome} <button class="mini" data-apri="{_q(a.get("i"))}" data-t="{_q(a.get("t"))}" data-u="0">Apri</button></p>')
    h.append(f'<div class="b"><button data-apri="{i}" data-t="{_q(t)}" data-u="{ms}" aria-label="Apri {_q(t)}">Apri</button>'
             f'<button data-chiudi="{i}" data-t="{_q(t)}" data-u="{max(ms, da)}" aria-label="Chiudi {_q(t)}">Chiudi</button></div></article>')
    return "".join(h)


def corpo(voci, nota=""):
    """Il contenuto che si aggiorna da solo."""
    vv = [v for v in voci if not v.get("x") and not v.get("cop")]
    att, lav, rec = ([v for v in vv if v.get("s") == s and not (s == "recente" and v.get("sotto"))] for s in ("aspetta", "lavora", "recente"))
    n = len(att)
    h = [f'<p class="n"><b>{n}</b> {"aspetta te" if n == 1 else "aspettano te"}</p>']
    h.append('<div class="g">' + "".join(map(_casella, att)) + "</div>" if att else '<p class="vuoto">Nessuno ti aspetta.</p>')
    if lav:
        h.append(f'<h3>Al lavoro <span>{len(lav)}</span></h3><div class="g">' + "".join(map(_casella, lav)) + "</div>")
    if rec:
        h.append(f'<details><summary>Recenti <span>{len(rec)}</span></summary><div class="g">' + "".join(map(_casella, rec)) + "</div></details>")
    if nota:
        h.append(f'<p class="nota">{E(nota)}</p>')
    return "".join(h)


CSS = """
:root{--bg:#1c1b19;--pan:#262522;--bd:#4a4741;--tx:#ece9e3;--tx2:#aaa59c;--gi:#f2cd3c;--ve:#5fe04a;--or:#e8b04b;--ro:#f0705c}
@media (prefers-color-scheme:light){:root{--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--gi:#c79a00;--ve:#2f9e1f;--or:#8a5a00;--ro:#b8321f}}
*{box-sizing:border-box}body{margin:0 auto;max-width:1500px;padding:0 16px 40px;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.sw{position:sticky;top:0;z-index:2;display:flex;justify-content:flex-end;background:var(--bg);padding:12px 0 8px}
.sw a{font-size:14px;padding:9px 14px;border:1px solid var(--bd);color:var(--tx2);background:var(--pan);text-decoration:none}
.sw a:first-child{border-radius:8px 0 0 8px;border-right:0}.sw a:last-child{border-radius:0 8px 8px 0}.sw a.on{background:#e8b04b;border-color:#e8b04b;color:#1c1b19;font-weight:600}
.n{font-size:19px;font-weight:600;margin:0 0 14px}.n b{font-size:32px;color:var(--or);margin-right:4px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr));gap:16px}
article{display:flex;flex-direction:column;min-width:0;min-height:160px;background:var(--pan);border:1px solid var(--bd);border-radius:10px;padding:14px 16px}
.aspetta{border:2px solid var(--tx2)}.risp{border-color:var(--gi)}.appr{border-color:var(--ve)}
small{font-size:14px;color:var(--tx2)}h2{margin:2px 0 6px;font-size:19px;line-height:1.3;overflow-wrap:anywhere}
.st{margin:0 0 8px;font-size:15px;color:var(--tx2)}.aspetta .st{color:var(--tx);font-weight:600}
.leg{margin:0 0 10px;font-size:14px;color:var(--tx2);overflow-wrap:anywhere}.leg b{color:var(--tx);font-weight:600}.leg.an{color:var(--or);font-weight:600}
h3,summary{margin:26px 0 12px;font-size:17px;font-weight:600}summary{cursor:pointer;padding:6px 0}h3 span,summary span{color:var(--tx2);font-weight:400;margin-left:6px}
.b{margin-top:auto;display:flex;gap:8px}button{font:inherit;font-weight:600;min-height:44px;padding:6px 14px;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--tx);cursor:pointer}
.b button:first-child{flex:1}.b button:last-child{font-weight:400}.mini{min-height:32px;padding:2px 10px;font-size:14px;margin-left:6px}
button:hover{border-color:var(--tx2)}:focus-visible{outline:3px solid var(--or);outline-offset:2px}.vuoto{font-size:18px;color:var(--tx2);padding:24px 0}.nota{font-size:14px;color:var(--tx2);margin:28px 0 0}
#av{position:fixed;left:16px;right:16px;bottom:16px;max-width:520px;margin:auto;padding:12px 16px;border-radius:8px;background:var(--tx);color:var(--bg);font-weight:600;display:flex;gap:12px;align-items:center;justify-content:space-between}#av[hidden],#av button[hidden]{display:none}#av button{min-height:36px}
.avv{border:1px solid var(--or);border-radius:8px;padding:10px 14px;margin:0 0 14px}
"""

JS = """
const C=document.getElementById("c"),A=document.getElementById("av"),AT=A.firstChild,AB=A.lastChild,H={"X-Cruscotto":"1","Content-Type":"application/json"};let via=0;
function avviso(t,ms,annulla){AT.textContent=t;AB.hidden=!annulla;AB.onclick=annulla||null;A.hidden=false;clearTimeout(via);if(ms)via=setTimeout(()=>A.hidden=true,ms);}
function tempi(){C.querySelectorAll(".q").forEach(q=>{const m=Math.max(0,(Date.now()-q.dataset.ms)/60000);q.textContent=m<1?"meno di 1 min":m<60?Math.floor(m)+" min":m<1440?Math.floor(m/60)+" h":Math.floor(m/1440)+" g";});}
let ultimo=C.innerHTML,giu=false,giro=0,salvo=0;
const post=(u,o)=>{salvo++;return fetch(u,{method:"POST",headers:H,body:JSON.stringify(o)}).then(r=>{if(!r.ok)throw 0;}).finally(()=>{salvo--;giro++;});};
function apri(b){const i=b.dataset.apri,t=b.dataset.t,cx=i.startsWith("cx_"),id=encodeURIComponent(cx?i.slice(3):i);avviso("Apro la sessione...");
fetch(cx?"/codex/apri?id="+id:"/apri?m=qui&id="+id+"&t="+encodeURIComponent(t),{headers:{"X-Cruscotto":"1"}}).then(async r=>{const x=await r.text();
if(cx&&r.status==404){location.href="codex://threads/"+id;avviso("Apro in Codex",3000);return;}
avviso(r.ok?"Sessione aperta":"Non aperta: "+x,r.ok?3000:9000);if(r.ok&&!cx&&+b.dataset.u)post("/personalizza",{tipo:"visto",id:i,u:+b.dataset.u}).catch(()=>{});}).catch(()=>avviso("Il cruscotto non risponde",9000));}
function chiudi(i,t,u){post("/fatto",{id:i,ult:u}).then(()=>{avviso((u===null?"Riaperta: ":"Chiusa: ")+t,u===null?3000:12000,u===null?null:()=>chiudi(i,t,null));aggiorna();}).catch(()=>avviso("Non salvato: riprova",9000));}
C.addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;if(b.dataset.apri)apri(b);else if(b.dataset.chiudi)chiudi(b.dataset.chiudi,b.dataset.t,+b.dataset.u);});
function aggiorna(){if(salvo)return;const mio=++giro;fetch("/standard/corpo",{headers:{"X-Sfondo":"1"}}).then(r=>{if(!r.ok)throw 0;return r.text();}).then(h=>{if(mio!==giro)return;if(giu){giu=false;A.hidden=true;}
if(h===ultimo)return;ultimo=h;const d=C.querySelector("details"),ap=d&&d.open,f=document.activeElement.getAttribute("aria-label");C.innerHTML=h;const n=C.querySelector("details");if(n)n.open=ap;tempi();
if(f){const x=[...C.querySelectorAll("button")].find(b=>b.getAttribute("aria-label")===f);if(x)x.focus({preventScroll:true});}}).catch(()=>{if(mio===giro){giu=true;avviso("Dati non aggiornati: riprovo da solo");}});}
tempi();setInterval(tempi,30000);setInterval(aggiorna,15000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)aggiorna();});
"""


def pagina(contenuto, avviso=""):
    avv = f'<p class="avv">{E(avviso)}</p>' if avviso else ""
    return ('<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Cruscotto Daily</title><style>{CSS}</style></head><body>'
            '<nav class="sw" aria-label="vista"><a class="on" aria-current="page" href="/vista?v=std">Standard</a><a href="/vista?v=svil">Sviluppatore</a></nav>'
            f'{avv}<main id="c">{contenuto}</main><div id="av" role="status" hidden><span></span><button hidden>Annulla</button></div><script>{JS}</script></body></html>')
