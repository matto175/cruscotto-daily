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
  const ww = p.windows().filter(x => { try { return x.name() === t; } catch (e) { return false; } });
  if (ww.length !== 1) return 'link';  // nessuna o più finestre con lo stesso titolo: si apre per ID, non si indovina
  const w = ww[0];
  try { if (w.attributes['AXMinimized'].value()) w.attributes['AXMinimized'].value = false; } catch (e) {}
  try { w.actions['AXRaise'].perform(); } catch (e) {}
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications;
  for (let i = 0; i < apps.count; i++) { const a = apps.objectAtIndex(i); if (ObjC.unwrap(a.localizedName) === 'Claude') a.activateWithOptions(2); }
  try { w.actions['AXRaise'].perform(); } catch (e) {}
  return 'finestra';
}
A
)
if [ "$esito" = "finestra" ]; then echo "portata in primo piano la sua finestra"; exit 0; fi
if [ "$MODO" != "nuova" ]; then
  open "claude://claude.ai/epitaxy/$ID" && echo "aperta nella finestra principale" || echo "apertura non riuscita"; exit 0
fi
if [ -x "$QUI/nuova_finestra" ] && [ -n "$TITOLO" ]; then
  msg=$("$QUI/nuova_finestra" "$TITOLO" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then echo "$msg"; exit 0; fi
  if [ $rc -eq 5 ]; then echo "$msg"; exit 0; fi  # il clic è partito: non aprire anche il link
else
  msg="apertura in nuova finestra non disponibile"
fi
if open "claude://claude.ai/epitaxy/$ID"; then echo "aperta nella finestra principale ($msg)"; else echo "apertura non riuscita ($msg)"; fi
