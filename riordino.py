"""Vista Sviluppatore riordinata (23/12/2026): una lista sola, per stato o per commessa. Solo Apri e Chiudi.

I dati arrivano già ragionati da elenco.py; qui c'è solo l'aspetto. Le novità si provano qui, mai nella Standard.
"""
import html, json

E = html.escape


def js(x):
    return json.dumps(x, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


CSS = """
:root,html[data-tema=scuro]{--bg:#1c1b19;--pan:#262522;--bd:#4a4741;--tx:#ece9e3;--tx2:#aaa59c;--gi:#f2cd3c;--ve:#5fe04a;--or:#e8b04b;--su:#1c1b19;color-scheme:dark}
@media (prefers-color-scheme:light){html:not([data-tema=scuro]){--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--gi:#c79a00;--ve:#2f9e1f;--or:#8a5a00;--su:#fff;color-scheme:light}}
html[data-tema=chiaro]{--bg:#f6f4f0;--pan:#fff;--bd:#cfcac1;--tx:#1f1d1a;--tx2:#625d55;--gi:#c79a00;--ve:#2f9e1f;--or:#8a5a00;--su:#fff;color-scheme:light}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0 auto;max-width:1500px;padding:0 16px 72px;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
button,select{font:inherit;color:var(--tx);background:var(--pan);border:1px solid var(--bd);border-radius:8px;padding:7px 14px;min-height:40px;cursor:pointer}button:hover,select:hover,.bt:hover{border-color:var(--tx2)}
:focus-visible{outline:3px solid var(--or);outline-offset:2px}
.top{position:sticky;top:0;z-index:3;background:var(--bg);display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:12px 0}
.top input{flex:1 1 120px;max-width:300px;min-width:0;font:inherit;padding:7px 12px;min-height:40px;border:1px solid var(--bd);border-radius:8px;background:var(--pan);color:var(--tx)}
.n{font-size:17px;font-weight:600;margin-right:auto}.n b{font-size:30px;color:var(--or);margin-right:5px}
.seg{display:inline-flex}.seg button,.seg a{border-radius:0;margin-left:-1px}.seg>:first-child{border-radius:8px 0 0 8px}.seg>:last-child{border-radius:0 8px 8px 0}.seg .on{background:var(--or);border-color:var(--or);color:var(--su);font-weight:600}
.bt{display:inline-flex;align-items:center;min-height:40px;padding:7px 14px;border:1px solid var(--bd);border-radius:8px;background:var(--pan);color:var(--tx);text-decoration:none}
.menu{position:relative}.menu>div{position:absolute;right:0;top:46px;width:min(330px,calc(100vw - 32px));max-height:calc(100dvh - 90px);overflow:auto;background:var(--pan);border:1px solid var(--tx2);border-radius:10px;padding:4px 16px 14px}
.menu h4{margin:14px 0 6px;font-size:14px;color:var(--tx2);font-weight:600}.menu .v{display:flex;flex-wrap:wrap;gap:6px}.menu .v .bt,.menu .v button:not(.on){background:var(--bg)}.menu .v .bt,.menu .v button{font-size:15px;padding:5px 12px}
.menu label{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:6px 0;font-size:15px}.menu select{background:var(--bg);padding:5px 8px}.menu input[type=checkbox]{flex:none;width:22px;height:22px;min-height:0;padding:0;accent-color:var(--or)}
.menu ul{list-style:none;margin:0;padding:0;font-size:15px}.menu li{margin:4px 0}.menu li::before{content:"";display:inline-block;width:14px;height:14px;border:2px solid var(--c);border-radius:4px;margin-right:8px;vertical-align:-2px}
h2{font-size:17px;margin:26px 0 12px}h2 span,summary span{color:var(--tx2);font-weight:400;margin-left:8px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));gap:16px}
.c{display:flex;flex-direction:column;min-width:0;min-height:160px;background:var(--pan);border:1px solid var(--bd);border-radius:10px;padding:12px 14px}.c.aspetta{border:2px solid var(--tx2)}.c.risp.aspetta{border-color:var(--gi)}.c.appr.aspetta{border-color:var(--ve)}
.c small{color:var(--tx2);font-size:14px}.c h3{margin:2px 0 6px;font-size:18px;line-height:1.3;overflow-wrap:anywhere}.st{font-size:14px;color:var(--tx2);margin:0 0 6px}.aspetta .st{color:var(--tx);font-weight:600}
.mini{min-height:30px;padding:2px 10px;font-size:14px;margin-left:6px}.an{color:var(--or);font-weight:600}.dom{margin:0 0 8px;font-size:15px;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.leg{font-size:14px;margin:0 0 10px;color:var(--tx2);overflow-wrap:anywhere}.leg b{color:var(--tx);font-weight:600}.leg.an{color:var(--or)}
.b{margin-top:auto;display:flex;gap:8px}.b button:first-child{flex:1;font-weight:600}
main>details{border-top:1px solid var(--bd)}main>details>summary{padding:11px 4px;cursor:pointer;font-weight:600}summary i{font-style:normal;color:var(--or);margin-left:8px}main>details>.g{padding:6px 0 18px}
.r{display:flex;gap:12px;align-items:center;padding:5px 4px 5px 20px}.r b{font-weight:500;flex:1;min-width:0;overflow-wrap:anywhere}.r.madre b{font-weight:700}.r small{color:var(--tx2)}.r.aspetta small{color:var(--or);font-weight:600}.r b em{font-style:normal;font-weight:400;font-size:14px;color:var(--tx2);margin-left:8px}.r.x b{color:var(--tx2)}
.f{margin-left:30px;border-left:2px solid var(--bd)}.f .r{padding-left:14px}
.vuoto,.nota{color:var(--tx2)}.vuoto{font-size:18px;padding:20px 0}.nota{font-size:14px;margin:28px 0 0}
#av{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);display:flex;gap:12px;align-items:center;max-width:calc(100vw - 32px);background:var(--pan);border:1px solid var(--tx2);border-radius:10px;padding:8px 14px;z-index:4;overflow-wrap:anywhere}
@media (max-width:620px){.top{position:static}.n{flex:1 0 100%}.top input{max-width:none}.r{flex-wrap:wrap}.r b{flex:1 0 100%}.r small{flex:1}.f{margin-left:16px}.menu{position:static}.menu>div{left:16px;right:16px;top:auto;width:auto;max-height:none}button,select,.bt{min-height:44px}.mini{min-height:36px}}
"""

JS = r"""
const $=i=>document.getElementById(i),e=(t,c,x)=>{const n=document.createElement(t);if(c)n.className=c;if(x!=null)n.textContent=x;return n};
const leggi=(k,p)=>{try{return localStorage.getItem(k)||p}catch{return p}},tieni=(k,v)=>{try{localStorage.setItem(k,v)}catch{}};
let D=DATI,modo=leggi("r-modo","stato")=="comm"?"comm":"stato",chiuse=leggi("r-chiuse","0")=="1",giro=0,scritture=0,ultimo=JSON.stringify(DATI),giu=false,tv=0;
let aree={};try{aree=JSON.parse(leggi("r-aree","{}"))||{}}catch{}
const da=u=>{const m=Math.max(0,(Date.now()-u)/6e4);return m<1?"meno di 1 min":m<60?Math.floor(m)+" min":m<1440?Math.floor(m/60)+" h":Math.floor(m/1440)+" g"};
const st=d=>d.x?"Chiusa":d.s=="aspetta"?({appr:"Aspetta il tuo sì da ",risp:"Aspetta una risposta da "}[d.g]||"Da guardare, ferma da ")+da(d.da||d.ms):d.s=="lavora"?"Sta lavorando":(d.nv?"Stato non verificabile, ferma da ":"Ferma da ")+da(d.ms);
function avviso(t,ms,bott,fa){$("av").firstChild.textContent=t;const b=$("av").lastChild;b.hidden=!bott;b.textContent=bott||"";b.onclick=fa||null;$("av").hidden=false;clearTimeout(tv);if(ms)tv=setTimeout(()=>$("av").hidden=true,ms)}
const H={"X-Cruscotto":"1","Content-Type":"application/json"};
function post(u,o){scritture++;return fetch(u,{method:"POST",headers:H,body:JSON.stringify(o)}).then(r=>{if(!r.ok)throw Error(r.status==403?"non consentito da questo dispositivo":"errore "+r.status)}).finally(()=>{scritture--;giro++})}
async function apri(i,t){const d=D.voci.find(v=>v.i==i)||{i,t,f:i.startsWith("cx_")?"Codex":"Claude",ms:0};avviso("Apro "+(d.t||"la sessione")+"...");
try{const cx=d.f=="Codex",id=cx?i.slice(3):i,r=await fetch((cx?"/codex/apri?id="+encodeURIComponent(id):"/apri?m=qui&id="+encodeURIComponent(id)+"&t="+encodeURIComponent(d.t)),{headers:{"X-Cruscotto":"1"}}),x=await r.text();
if(cx&&r.status==404){location.href="codex://threads/"+id;return avviso("Apro in Codex",3000)}
avviso(r.ok?"Aperta: "+d.t:"Non aperta: "+x,r.ok?3000:9000);if(r.ok&&!cx&&d.ms)post("/personalizza",{tipo:"visto",id:i,u:d.ms}).catch(()=>{})}catch{avviso("Il Cruscotto non risponde",9000)}}
function chiudi(d,si){const ult=si?Math.max(d.ms,d.da||0):null;post("/fatto",{id:d.i,ult}).then(()=>{avviso((si?"Chiusa: ":"Riaperta: ")+d.t,si?12000:3000,si?"Annulla":"",()=>chiudi(d,false));return aggiorna()}).catch(x=>avviso("Non salvato: "+(x.message||"il Cruscotto non risponde"),9000))}
const bott=(t,k,fa,c)=>{const b=e("button",c||"",t);b.dataset.k=k;b.onclick=fa;return b};
function casella(d){const c=e("article","c "+d.s+" "+(d.g||""));c.append(e("small","",[d.a,D.voci.some(v=>v.f=="Codex")&&(d.f=="Claude"?"Claude Code":d.f),d.n?"principale":""].filter(Boolean).join(" · ")),e("h3","",d.t),e("p","st",st(d)));
if(d.q&&d.s=="aspetta"){const k=e("p","dom",d.q);k.title=d.q;c.append(k)}
if(d.mt){const l=e("p","leg","↳ Principale: ");l.append(e("b","",d.mt));c.append(l)}
(d.s=="aspetta"?d.anche:[]).forEach(a=>{const l=e("p","leg an",a.p?"Aspetta anche la principale ":"Aspetta anche "+a.t+" ");const b=bott("Apri","m:"+d.i+a.i,()=>apri(a.i,a.t),"mini");b.setAttribute("aria-label","Apri "+a.t);l.append(b);c.append(l)});
const b=e("div","b"),x=bott("Apri","a:"+d.i,()=>apri(d.i)),y=bott(d.x?"Riapri":"Chiudi","c:"+d.i,()=>chiudi(d,!d.x));x.setAttribute("aria-label","Apri "+d.t);y.setAttribute("aria-label",(d.x?"Riapri ":"Chiudi ")+d.t);b.append(x,y);c.append(b);return c}
function riga(d,area,figlie,visti){if(visti.has(d.i))return[];visti.add(d.i);const ff=(figlie[d.i]||[]).filter(f=>area.has(f.i)&&!visti.has(f.i)),r=e("div","r "+d.s+(ff.length?" madre":"")+(d.x?" x":"")),b=e("b","",d.t);
if(ff.length)b.append(e("em","",ff.length==1?"1 figlia":ff.length+" figlie"));if(d.mt&&!area.has(d.m))b.append(e("em","","↳ figlia di "+d.mt));if(d.f=="Codex")b.append(e("em","","Codex"));
const x=bott("Apri","a:"+d.i,()=>apri(d.i));x.setAttribute("aria-label","Apri "+d.t);r.append(b,e("small","",st(d)),x);if(d.x)r.append(bott("Riapri","c:"+d.i,()=>chiudi(d,false)));
const o=[r];if(ff.length){const z=e("div","f");ff.forEach(f=>z.append(...riga(f,area,figlie,visti)));o.push(z)}return o}
function disegna(){const m=$("m"),q=$("q").value.trim().toLowerCase(),fuoco=document.activeElement&&document.activeElement.dataset?document.activeElement.dataset.k:null,y=scrollY;
const L=D.voci.filter(d=>(!d.x||chiuse)&&(!q||(d.t+" "+d.a+" "+d.mt+" "+d.f).toLowerCase().includes(q)));m.replaceChildren();
$("n").textContent=D.n;$("nt").textContent=D.n==1?"aspetta te":"aspettano te";document.title=(D.n?"("+D.n+") ":"")+"Cruscotto Daily";
document.querySelectorAll("#modo button").forEach(b=>{b.classList.toggle("on",b.dataset.v==modo);b.setAttribute("aria-pressed",b.dataset.v==modo)});
if(modo=="stato"){if(!D.n&&!q)m.append(e("p","vuoto","Nessuno ti aspetta."));
[["aspetta","Aspettano te"],["lavora","Al lavoro"],["recente","Recenti"],["x","Chiuse"]].forEach(([s,n])=>{const x=L.filter(d=>s=="x"?d.x:!d.x&&d.s==s&&(q||(!d.cop&&!d.sotto)));if(!x.length)return;const h=e("h2","",n),g=e("div","g");h.append(e("span","",x.length));x.forEach(d=>g.append(casella(d)));m.append(h,g)});
if(q){const x=L.filter(d=>d.s=="ferma"&&!d.x);if(x.length){const h=e("h2","","Più vecchie"),g=e("div","g");h.append(e("span","",x.length));x.forEach(d=>g.append(casella(d)));m.append(h,g)}}}
else{const A={},F={};L.forEach(d=>{(A[d.a]??=[]).push(d);if(d.m)(F[d.m]??=[]).push(d)});
Object.entries(A).map(([a,x])=>[a,x,x.filter(d=>d.s=="aspetta").length]).sort((x,y)=>y[2]-x[2]||(x[0]=="Non assegnate")-(y[0]=="Non assegnate")||x[0].localeCompare(y[0],"it")).forEach(([a,x,n])=>{const Z=e("details");Z.open=q?true:a in aree?aree[a]:n>0;
const s=e("summary","",a);s.dataset.k="s:"+a;s.append(e("span","",x.length));if(n)s.append(e("i","",n==1?"1 aspetta te":n+" aspettano te"));Z.append(s);s.onclick=()=>{if(!q){aree[a]=!Z.open;tieni("r-aree",JSON.stringify(aree))}};
const area=new Set(x.map(d=>d.i)),v=new Set;x.filter(d=>!area.has(d.m)).concat(x).forEach(d=>Z.append(...riga(d,area,F,v)));m.append(Z)})}
if(!L.length&&q)m.append(e("p","vuoto","Nessuna sessione con \""+$("q").value.trim()+"\"."));if(D.nota)m.append(e("p","nota",D.nota));
if(fuoco){const f=[...m.querySelectorAll("[data-k]")].find(b=>b.dataset.k==fuoco);if(f)f.focus({preventScroll:true})}scrollTo(0,y)}
async function aggiorna(){if(scritture)return;const mio=++giro;try{const r=await fetch("/riordino.json"+location.search,{headers:{"X-Sfondo":"1"}});if(!r.ok)throw 0;const t=await r.text();if(mio!=giro)return;
if(giu){giu=false;$("av").hidden=true}const n=JSON.parse(t),c=JSON.stringify(n);D=n;if(c!=ultimo){ultimo=c;disegna()}}catch{if(mio==giro){giu=true;avviso("Dati non aggiornati: riprovo da solo")}}}
$("modo").onclick=x=>{const v=x.target.dataset.v;if(v){modo=v;tieni("r-modo",v);disegna()}};$("q").oninput=disegna;
const menu=a=>{$("mm").hidden=!a;$("mb").setAttribute("aria-expanded",a)};$("mb").onclick=()=>menu($("mm").hidden);
document.addEventListener("click",x=>{if(!x.target.closest("#mw"))menu(false)});document.addEventListener("keydown",x=>{if(x.key=="Escape"&&!$("mm").hidden){menu(false);$("mb").focus()}});
const R=document.documentElement;function tema(t,si){R.dataset.tema=t;if(si)tieni("tema",t);document.querySelectorAll("#tema button").forEach(b=>{b.classList.toggle("on",b.dataset.v==t);b.setAttribute("aria-pressed",b.dataset.v==t)})}
$("tema").onclick=x=>{if(x.target.dataset.v)tema(x.target.dataset.v,true)};tema(["chiaro","scuro"].includes(leggi("tema",""))?leggi("tema",""):"sistema");
function zoom(d){let z=parseFloat(leggi("zoom","1"))||1;z=d==0?1:Math.min(2,Math.max(.7,Math.round((z+(d||0))*10)/10));if(d!=null)tieni("zoom",z);R.style.zoom=z;$("zv").textContent=Math.round(z*100)+"%"}
$("zm").onclick=()=>zoom(-.1);$("zv").onclick=()=>zoom(0);$("zp").onclick=()=>zoom(.1);zoom();
$("calde").onchange=x=>{document.cookie="calde="+x.target.value+";path=/;max-age=31536000;SameSite=Lax";aggiorna()};
$("ore").onchange=x=>{location.search="?ore="+x.target.value};
$("chiuse").checked=chiuse;$("chiuse").onchange=x=>{chiuse=x.target.checked;tieni("r-chiuse",chiuse?"1":"0");disegna()};
disegna();setInterval(()=>{if(!document.hidden)aggiorna()},10000);setInterval(()=>{if(!document.hidden&&!$("m").contains(document.activeElement))disegna()},60000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)aggiorna()});
"""

ORE = [(48, "2 giorni"), (72, "3 giorni"), (168, "1 settimana"), (720, "1 mese")]
CALDE = [(6, "6 ore"), (12, "12 ore"), (24, "24 ore"), (48, "2 giorni"), (72, "3 giorni"), (168, "1 settimana")]


def _scelte(coppie, ora):
    if ora not in [v for v, _ in coppie]:
        coppie = coppie + [(ora, f"{ora} ore")]
    return "".join(f'<option value="{v}"{" selected" if v == ora else ""}>{E(t)}</option>' for v, t in coppie)


def pagina(dati, ore=48, calde=12, strumenti=(), altro=(), zibaldone=False, laboratorio=False):
    """strumenti e altro: coppie (indirizzo, nome) davvero presenti su questo computer."""
    voci = lambda cc: "".join(f'<a class="bt" href="{E(u, quote=True)}">{E(n)}</a>' for u, n in cc)
    str_ = f'<h4>Strumenti</h4><div class="v">{voci(strumenti)}</div>' if strumenti else ""
    alt = f'<h4>Altro</h4><div class="v">{voci(altro)}</div>' if altro else ""
    zib = '<a class="bt" id="zib" href="/zibaldone">Zibaldone</a>' if zibaldone else ""
    zib += '<a class="bt" id="lab" href="/laboratorio">Laboratorio</a>' if laboratorio else ""
    return f"""<!doctype html><html lang="it" data-tema="sistema"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cruscotto Daily</title><style>{CSS}</style></head><body>
<header class="top"><span class="n" role="status"><b id="n"></b><span id="nt"></span></span><input id="q" type="search" placeholder="cerca" aria-label="cerca una sessione">
<span class="seg" id="modo" role="group" aria-label="ordina la lista"><button data-v="stato">Per stato</button><button data-v="comm">Per commessa</button></span>{zib}
<span class="menu" id="mw"><button id="mb" aria-expanded="false" aria-controls="mm">Menu</button><div id="mm" hidden>{str_}
<h4>Aspetto</h4><div class="v"><span class="seg" id="tema" role="group" aria-label="tema"><button data-v="sistema">Auto</button><button data-v="chiaro">Chiaro</button><button data-v="scuro">Scuro</button></span>
<span class="seg" role="group" aria-label="dimensione del testo"><button id="zm" aria-label="testo più piccolo">A-</button><button id="zv">100%</button><button id="zp" aria-label="testo più grande">A+</button></span></div>
<h4>Che cosa vedo</h4><label>Recenti <select id="calde">{_scelte(CALDE, int(calde))}</select></label><label>Elenco completo <select id="ore">{_scelte(ORE, int(ore))}</select></label><label>Mostra anche le chiuse <input type="checkbox" id="chiuse"></label>
<h4>Colori</h4><ul><li style="--c:var(--ve)">aspetta il tuo sì</li><li style="--c:var(--gi)">aspetta una risposta</li><li style="--c:var(--tx2)">da guardare</li></ul>{alt}</div></span>
<nav class="seg" aria-label="vista"><a class="bt" href="/vista?v=std">Standard</a><a class="bt on" aria-current="page" href="/vista?v=svil">Sviluppatore</a></nav></header>
<main id="m"></main><div id="av" role="status" hidden><span></span><button hidden></button></div>
<script>const DATI={js(dati)};</script><script>{JS}</script></body></html>"""
