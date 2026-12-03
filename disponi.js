// Dispone le finestre dell'app Claude sullo schermo principale, lasciando libero il cruscotto.
// Uso: osascript -l JavaScript disponi.js <n|0> [auto|principale|colonne|griglia]   (0 = tutte quelle che entrano).
// Serve il permesso Accessibilità.
// - area utile = schermo meno Dock e barra dei menu, meno la striscia occupata dalla finestra Cruscotto Daily
//   se sta su un lato;
// - principale: la finestra in primo piano a sinistra, larga il 40% (almeno 900 punti), le altre in griglia accanto;
// - colonne: tutte affiancate a tutta altezza;
// - griglia: celle il più vicino possibile a 4:3, con meno caselle vuote;
// - auto: principale sugli schermi molto larghi (oltre 2,2:1) con 3 o più finestre, altrimenti griglia.
ObjC.import('AppKit');
const MINW = 640, MINH = 460, FORMA = 1.33;

function griglia(k, W, H) {
  let best = null;
  for (let c = 1; c <= k; c++) {
    const r = Math.ceil(k / c), w = W / c, h = H / r;
    if (w < MINW || h < MINH) continue;
    const s = Math.abs(Math.log((w / h) / FORMA)) + 0.3 * (c * r - k);
    if (!best || s < best.s) best = { c, r, s };
  }
  return best;
}

// controllo finale: l'app applica alcuni cambi in ritardo; si rilegge tutto e si rimette chi è fuori posto
function ricontrolla() {
  for (let g = 0; g < 4; g++) {
    delay(0.3);
    let fuori = 0;
    for (const [f, x, y, w, h] of PIANO) {
      let p, s; try { p = f.position(); s = f.size(); } catch (e) { continue; }
      if (Math.abs(p[0] - x) > 3 || Math.abs(p[1] - y) > 3 || Math.abs(s[0] - w) > 3 || Math.abs(s[1] - h) > 3) {
        fuori++; try { f.size = [Math.round(w), Math.round(h)]; f.position = [Math.round(x), Math.round(y)]; f.size = [Math.round(w), Math.round(h)]; } catch (e) {}
      }
    }
    if (!fuori) return g;
  }
  return -1;
}

function primoPiano(fin) {
  for (let i = fin.length - 1; i >= 0; i--) { try { fin[i].actions['AXRaise'].perform(); } catch (e) {} }
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications;
  for (let i = 0; i < apps.count; i++) { const a = apps.objectAtIndex(i); if (ObjC.unwrap(a.localizedName) === 'Claude') a.activateWithOptions(3); }
}

// prima la dimensione, poi la posizione, e si ripete: macOS sposta o riduce una finestra che uscirebbe dallo schermo
// con la dimensione vecchia, e l'app può applicare i cambi con ritardo
const PIANO = [];
function metti(f, x, y, w, h) {
  PIANO.push([f, x, y, w, h]);
  const P = [Math.round(x), Math.round(y)], S = [Math.round(w), Math.round(h)];
  for (let i = 0; i < 4; i++) {
    try { f.size = S; f.position = P; f.size = S; } catch (e) {}
    delay(0.05);
    let p, s;
    try { p = f.position(); s = f.size(); } catch (e) { return; }
    if (Math.abs(p[0] - P[0]) < 3 && Math.abs(p[1] - P[1]) < 3 && Math.abs(s[0] - S[0]) < 3 && Math.abs(s[1] - S[1]) < 3) return;
  }
}

function inGriglia(fin, k, x0, y0, W, H) {
  const g = griglia(k, W, H);
  if (!g) return null;
  const w = W / g.c, h = H / g.r;
  for (let i = 0; i < k; i++) {
    const r = Math.floor(i / g.c), c = i % g.c;
    const ultima = r === g.r - 1, nUlt = k - (g.r - 1) * g.c;  // l'ultima riga incompleta si allarga
    const wi = ultima ? W / nUlt : w;
    metti(fin[i], x0 + (ultima ? (i - (g.r - 1) * g.c) * wi : c * w), y0 + r * h, wi, h);
  }
  return g.c + 'x' + g.r;
}

function run(argv) {
  const n = parseInt(argv[0] || '0', 10);
  let modo = argv[1] || 'auto';
  const se = Application('System Events');
  const fin = se.processes.byName('Claude').windows().filter(w => { try { return w.subrole() === 'AXStandardWindow'; } catch (e) { return false; } });
  const tot = fin.length;
  const sc = $.NSScreen.mainScreen, pieno = sc.frame, vis = sc.visibleFrame;
  let W = vis.size.width, H = vis.size.height;
  let x0 = vis.origin.x;
  // le coordinate delle finestre partono dall'angolo in alto a sinistra dello schermo PRINCIPALE (quello con la barra dei menu)
  const alto = $.NSScreen.screens.objectAtIndex(0).frame.size.height;
  const y0 = alto - vis.origin.y - H;
  // striscia del cruscotto
  let riserva = 0;
  try {
    const cw = se.processes.byName('Cruscotto Daily').windows()[0];
    const p = cw.position(), s = cw.size();
    const qui = p[0] + s[0] > x0 && p[0] < x0 + W && p[1] + s[1] > y0 && p[1] < y0 + H;  // cruscotto su questo schermo?
    if (!qui) throw 0;
    if (p[0] + s[0] / 2 > x0 + W / 2 && p[0] > x0 + W / 2) { riserva = x0 + W - p[0]; W = p[0] - x0; }
    else if (p[0] + s[0] < x0 + W / 2) { riserva = p[0] + s[0] - x0; x0 = p[0] + s[0]; W -= riserva; }
  } catch (e) {}
  let k = n > 0 ? Math.min(n, tot) : tot;
  if (k === 0) return JSON.stringify({ finestre: tot, disposte: 0 });
  if (modo === 'auto') modo = (W / H > 2.2 && k >= 3) ? 'principale' : 'griglia';
  let desc = null;
  if (modo === 'colonne') {
    while (k > 1 && W / k < MINW) k--;
    for (let i = 0; i < k; i++) metti(fin[i], x0 + i * W / k, y0, W / k, H);
    desc = k + ' colonne';
  } else if (modo === 'principale' && k >= 2) {
    const wp = Math.max(W * 0.4, Math.min(900, W / 2));
    metti(fin[0], x0, y0, wp, H);
    let r = k - 1, g = null;
    while (r > 0 && !(g = griglia(r, W - wp, H))) r--;
    if (r > 0) inGriglia(fin.slice(1), r, x0 + wp, y0, W - wp, H);
    k = r + 1;
    desc = 'principale + ' + (g ? g.c + 'x' + g.r : '0');
  } else {
    while (k > 1 && !griglia(k, W, H)) k--;
    desc = inGriglia(fin, k, x0, y0, W, H) || '1x1';
  }
  const rc = ricontrolla();
  primoPiano(fin);
  if (rc < 0) desc += ' (alcune finestre non hanno accettato la posizione)';
  return JSON.stringify({ finestre: tot, disposte: k, griglia: desc, schermo: [Math.round(W), Math.round(H)], cruscotto: Math.round(riserva) });
}
