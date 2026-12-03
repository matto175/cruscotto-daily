// Cruscotto Daily: apre una sessione di Claude Code in una NUOVA finestra, come il Cmd-clic sulla barra laterale.
// Uso: nuova_finestra "<titolo esatto della sessione>"
// Uscita: 0 aperta (verificata), 2 riga non trovata nella barra laterale, 3 titolo ambiguo, 4 permesso Accessibilità
// mancante, 5 clic fatto ma nessuna nuova finestra, 6 app Claude non aperta, 7 la riga è coperta da un'altra finestra.
import Cocoa
let target = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ""
if target == "--version" { print("nuova_finestra 1.4"); exit(0) }
if target.isEmpty { print("uso: nuova_finestra \"titolo\""); exit(1) }
guard let a = NSRunningApplication.runningApplications(withBundleIdentifier: "com.anthropic.claudefordesktop").first else { print("app Claude non aperta"); exit(6) }
guard AXIsProcessTrusted() else { print("manca il permesso Accessibilità"); exit(4) }
let app = AXUIElementCreateApplication(a.processIdentifier)
AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanTrue)  // espone la barra laterale (Electron)
func attr(_ e: AXUIElement, _ k: String) -> String { var v: CFTypeRef?; if AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success { return v as? String ?? "" }; return "" }
func el(_ e: AXUIElement, _ k: String) -> AXUIElement? { var v: CFTypeRef?; if AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success, let x = v, CFGetTypeID(x) == AXUIElementGetTypeID() { return (x as! AXUIElement) }; return nil }
// posizione e dimensione lette senza cast forzati: se l'app cambia sotto i piedi si esce con un messaggio, non con un crash
func punto(_ e: AXUIElement) -> CGPoint? { var v: CFTypeRef?; var p = CGPoint.zero; guard AXUIElementCopyAttributeValue(e, kAXPositionAttribute as CFString, &v) == .success, let x = v, CFGetTypeID(x) == AXValueGetTypeID(), AXValueGetValue(x as! AXValue, .cgPoint, &p) else { return nil }; return p }
func misura(_ e: AXUIElement) -> CGSize? { var v: CFTypeRef?; var s = CGSize.zero; guard AXUIElementCopyAttributeValue(e, kAXSizeAttribute as CFString, &v) == .success, let x = v, CFGetTypeID(x) == AXValueGetTypeID(), AXValueGetValue(x as! AXValue, .cgSize, &s) else { return nil }; return s }
func kids(_ e: AXUIElement) -> [AXUIElement] { var v: CFTypeRef?; if AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &v) == .success { return v as? [AXUIElement] ?? [] }; return [] }
func trova(_ e: AXUIElement, _ d: Int, _ out: inout [AXUIElement]) {
  if d > 40 { return }
  if attr(e, kAXRoleAttribute) == "AXStaticText" && attr(e, kAXValueAttribute) == target { out.append(e) }
  for x in kids(e) { trova(x, d + 1, &out) }
}
func finestre() -> [String] { var v: CFTypeRef?; AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &v); return (v as? [AXUIElement] ?? []).map { attr($0, kAXTitleAttribute) } }
var tt: [AXUIElement] = []
for _ in 0..<3 { tt = []; trova(app, 0, &tt); if !tt.isEmpty { break }; Thread.sleep(forTimeInterval: 0.7) }
// la stessa sessione compare una volta per finestra principale aperta: conta le righe in finestre diverse solo una volta
var perFinestra: [String: AXUIElement] = [:]
for t in tt { let w = el(t, kAXWindowAttribute as String); let k = w.map { attr($0, kAXTitleAttribute) } ?? "?"; if perFinestra[k] == nil { perFinestra[k] = t } }
if tt.isEmpty { print("riga non trovata nella barra laterale (gruppo chiuso o sessione archiviata?)"); exit(2) }
if tt.count > perFinestra.count { print("più sessioni con lo stesso titolo"); exit(3) }
let t = tt[0]
let prima = finestre().filter { $0 == target }.count
a.activate(options: [])
// il primo clic su un'app non in primo piano la attiva soltanto: si clicca solo quando Claude è davanti
for _ in 0..<20 { if NSWorkspace.shared.frontmostApplication?.processIdentifier == a.processIdentifier { break }; Thread.sleep(forTimeInterval: 0.1) }
Thread.sleep(forTimeInterval: 0.2)
if let w = el(t, kAXWindowAttribute as String) {  // la finestra della riga deve essere quella attiva, o il primo clic la attiva soltanto
  AXUIElementPerformAction(w, kAXRaiseAction as CFString)
  AXUIElementSetAttributeValue(w, kAXMainAttribute as CFString, kCFBooleanTrue)
  AXUIElementSetAttributeValue(w, kAXFocusedAttribute as CFString, kCFBooleanTrue)
}
AXUIElementPerformAction(t, "AXScrollToVisible" as CFString)
var p = CGPoint(x: -1, y: -1)
for _ in 0..<10 {  // aspetta che la barra laterale smetta di scorrere
  Thread.sleep(forTimeInterval: 0.15)
  guard let q = punto(t) else { print("riga della sessione non più leggibile"); exit(2) }
  if q == p { break }; p = q
}
guard let s = misura(t) else { print("riga della sessione non più leggibile"); exit(2) }
let c = CGPoint(x: p.x + min(s.width / 2, 40), y: p.y + s.height / 2)
let sistema = AXUIElementCreateSystemWide()
var sotto: AXUIElement?
AXUIElementCopyElementAtPosition(sistema, Float(c.x), Float(c.y), &sotto)
var pidSotto: pid_t = 0
if let x = sotto { AXUIElementGetPid(x, &pidSotto) }
var ok = false
if pidSotto == a.processIdentifier, let x = sotto {  // la riga o un suo discendente/antenato con lo stesso titolo
  var e: AXUIElement? = x
  for _ in 0..<6 { guard let y = e else { break }; if attr(y, kAXValueAttribute) == target || attr(y, kAXTitleAttribute) == target || attr(y, kAXDescriptionAttribute).hasPrefix(target) { ok = true; break }; e = el(y, kAXParentAttribute as String) }
}
if !ok { print("la riga della sessione è coperta da un'altra finestra"); exit(7) }
let src = CGEventSource(stateID: .hidSystemState)
// tutti gli eventi si creano prima di premere Command: se uno non si crea, si esce senza aver premuto nulla
guard let vecchio = CGEvent(source: nil)?.location,
      let cmdGiu = CGEvent(keyboardEventSource: src, virtualKey: 55, keyDown: true),
      let cmdSu = CGEvent(keyboardEventSource: src, virtualKey: 55, keyDown: false),
      let giu = CGEvent(mouseEventSource: src, mouseType: .leftMouseDown, mouseCursorPosition: c, mouseButton: .left),
      let su = CGEvent(mouseEventSource: src, mouseType: .leftMouseUp, mouseCursorPosition: c, mouseButton: .left),
      let torna = CGEvent(mouseEventSource: src, mouseType: .mouseMoved, mouseCursorPosition: .zero, mouseButton: .left)
else { print("eventi di sistema non disponibili"); exit(5) }
cmdGiu.flags = .maskCommand; cmdSu.flags = []
func cmdClic() {
  cmdGiu.post(tap: .cghidEventTap)
  Thread.sleep(forTimeInterval: 0.05)
  for e in [giu, su] { e.flags = .maskCommand; e.post(tap: .cghidEventTap); Thread.sleep(forTimeInterval: 0.08) }
  cmdSu.post(tap: .cghidEventTap)
}
func aperta(_ giri: Int) -> Bool { for _ in 0..<giri { Thread.sleep(forTimeInterval: 0.3); if finestre().filter({ $0 == target }).count > prima { return true } }; return false }
cmdClic()
// se il primo clic ha solo attivato la finestra (succede con Electron), un secondo Cmd-clic apre la sessione
var esito = aperta(5)
if !esito { cmdClic(); esito = aperta(10) }
torna.location = vecchio; torna.post(tap: .cghidEventTap)
if esito { print("aperta in una nuova finestra"); exit(0) }
print("clic fatto ma nessuna nuova finestra"); exit(5)
