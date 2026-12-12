#!/bin/bash
# 1) se la sessione ha già una finestra sua: la porta in primo piano (anche se ridotta nel Dock);
# 2) modo qui: altrimenti la apre nella finestra principale; modo nuova: in una NUOVA finestra con il Cmd-clic sulla barra laterale (nuova_finestra);
# 3) se non si può: apre il link nell'app (finestra principale) e dice perché.
QUI="$(cd "$(dirname "$0")" && pwd)"
ID="$1"; TITOLO="$2"; MODO="${3:-qui}"  # qui = sua finestra o principale; nuova = nuova finestra
esito=$(osascript -l JavaScript - "$TITOLO" <<'A' 2>/dev/null
ObjC.import('AppKit');
function run(argv) {
  const t = argv[0], p = Application('System Events').processes.byName('Claude');
  if (!t) return 'link';  // senza titolo (omonimie): mai cercare una finestra, si apre per ID
  const ww = p.windows().filter(x => { try { return x.name() === t; } catch (e) { return false; } });
  if (ww.length !== 1) return 'link';  // nessuna o più finestre con lo stesso titolo: si apre per ID, non si indovina
  const w = ww[0];
  try { if (w.attributes['AXMinimized'].value()) w.attributes['AXMinimized'].value = false; } catch (e) {}
  let su = false;
  try { w.actions['AXRaise'].perform(); su = true; } catch (e) {}
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications;
  for (let i = 0; i < apps.count; i++) { const a = apps.objectAtIndex(i); if (ObjC.unwrap(a.localizedName) === 'Claude') a.activateWithOptions(2); }
  try { w.actions['AXRaise'].perform(); su = true; } catch (e) {}
  if (!su) return 'link';
  delay(0.3);  // conferma solo se Claude è davvero davanti con quella finestra; altrimenti si apre per ID
  try { if (!p.frontmost()) return 'link'; const f = p.attributes['AXFocusedWindow'].value(); if (!f || f.name() !== t) return 'link'; } catch (e) { return 'link'; }
  return 'finestra';  // finestra non portata avanti: si apre per ID invece di dare un falso esito
}
A
)
if [ "$esito" = "finestra" ]; then echo "portata in primo piano la sua finestra"; exit 0; fi
if [ "$MODO" != "nuova" ]; then
  if open "claude://claude.ai/epitaxy/$ID"; then echo "aperta nella finestra principale"; exit 0; fi
  echo "apertura non riuscita"; exit 1
fi
# modo nuova: mai ripiegare sulla finestra principale (cambierebbe la sessione che vi è aperta); si dice perché non è riuscito
[ -x "$QUI/nuova_finestra" ] && [ -n "$TITOLO" ] || { echo "nuova finestra non disponibile: usa apri"; exit 0; }
msg=$("$QUI/nuova_finestra" "$TITOLO" 2>&1); rc=$?
if [ $rc -eq 7 ] && [ "$(cat "$QUI/sopra.txt" 2>/dev/null)" = "1" ]; then
  # la riga è coperta dal cruscotto "sempre sopra": lo si abbassa un attimo, si riprova, poi si rimette com'era
  : > "$QUI/sopra.ripristina"  # se il server interrompe lo script a tempo scaduto, è lui a rimettere "sempre sopra"
  printf 0 > "$QUI/sopra.tmp" && mv "$QUI/sopra.tmp" "$QUI/sopra.txt"; sleep 1.5
  msg=$("$QUI/nuova_finestra" "$TITOLO" 2>&1); rc=$?
  printf 1 > "$QUI/sopra.tmp" && mv "$QUI/sopra.tmp" "$QUI/sopra.txt"; rm -f "$QUI/sopra.ripristina"
fi
if [ $rc -eq 0 ]; then echo "$msg"; else echo "nuova finestra non aperta: $msg (la finestra principale non è stata toccata)"; fi
