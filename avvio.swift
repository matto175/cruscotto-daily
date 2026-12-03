// Cruscotto Daily: avvio del servizio. launchd lancia questo programma, che lancia Python con server.py e ne attende la fine.
// Serve a dare il permesso Accessibilità solo a lui (Impostazioni > Privacy > Accessibilità), non a tutto python3:
// macOS attribuisce i permessi dei processi figli al programma che li ha avviati.
// Uso: avvio <python3> <server.py>
import Foundation
let arg = CommandLine.arguments
if arg.count > 1 && arg[1] == "--version" { print("avvio 1.0"); exit(0) }
guard arg.count >= 3 else { FileHandle.standardError.write("uso: avvio <python3> <server.py>\n".data(using: .utf8)!); exit(64) }
let p = Process()
p.executableURL = URL(fileURLWithPath: arg[1])
p.arguments = Array(arg[2...])
for s in [SIGTERM, SIGINT, SIGHUP] { signal(s) { n in kill(0, n); exit(0) } }  // launchd ferma il servizio: si ferma anche Python
do { try p.run() } catch { FileHandle.standardError.write("avvio non riuscito: \(error)\n".data(using: .utf8)!); exit(1) }
p.waitUntilExit()
exit(p.terminationStatus)
