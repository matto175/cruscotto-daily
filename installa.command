#!/bin/bash
# Cruscotto Daily rev 0009 | installatore per macOS (doppio clic nel Finder).
# Installa in ~/dai-tools/cruscotto, avvia il servizio locale (porta 8765), crea l'app in ~/Applications.
# Non tocca i dati di Claude: li legge soltanto. Conserva ordine, "fatto" e preferenze di un'installazione precedente.
set -e
QUI="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/dai-tools/cruscotto"
APP="$HOME/Applications/Cruscotto Daily.app"
PLIST="$HOME/Library/LaunchAgents/com.dai.cruscotto.plist"
PORTA="${CRUSCOTTO_PORTA:-8765}"
case "$PORTA" in ''|*[!0-9]*) echo "Porta non valida: $PORTA"; exit 1;; esac
[ "$PORTA" -ge 1024 ] && [ "$PORTA" -le 65535 ] || { echo "Porta fuori intervallo (1024-65535): $PORTA"; exit 1; }

echo "Cruscotto Daily rev 0009: installazione"
[ -d "$HOME/Library/Application Support/Claude/claude-code-sessions" ] || {
  echo "ATTENZIONE: non trovo le sessioni dell'app Claude su questo Mac. Il cruscotto partirà vuoto."; }

PY="$(command -v python3 || true)"
[ -z "$PY" ] && [ -x /usr/bin/python3 ] && PY=/usr/bin/python3
[ -z "$PY" ] && { echo "Serve Python 3: installa gli Strumenti da riga di comando (xcode-select --install) e riprova."; exit 1; }
"$PY" -c 'import sys; assert sys.version_info >= (3, 8)' 2>/dev/null || { echo "Python 3.8 o successivo non disponibile ($PY): installa gli Strumenti da riga di comando (xcode-select --install) e riprova."; exit 1; }
PY="$("$PY" -c 'import os,sys;print(os.path.realpath(sys.executable))')"
# Homebrew: il percorso Cellar/<versione> sparisce a ogni aggiornamento; si usa quello stabile opt/<formula>
case "$PY" in */Cellar/*) ST="$(echo "$PY" | sed -E 's#/Cellar/([^/]+)/[^/]+/#/opt/\1/#')"; [ -x "$ST" ] && PY="$ST";; esac
echo "Python: $PY"
# prova di lettura dei moduli con questo Python, prima di toccare l'installazione esistente
for f in cruscotto.py server.py cache_ia.py consumi_cr.py radiografia.py saggi.py agenti.py standard.py elenco.py riordino.py strumenti.py lab_registro.py lab_agenda.py bottoni.py piattaforma.py; do
  "$PY" -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$QUI/$f" || { echo "Il file $f non si legge con $PY: installazione interrotta, nulla è cambiato."; exit 1; }
done

# 1) nuova versione preparata a parte: se qualcosa va storto, quella installata resta intatta
NUOVA="$(mktemp -d "$HOME/dai-tools/.cruscotto-nuova.XXXXXX" 2>/dev/null || { mkdir -p "$HOME/dai-tools"; mktemp -d "$HOME/dai-tools/.cruscotto-nuova.XXXXXX"; })"
trap 'rm -rf "$NUOVA"' EXIT
mkdir -p "$NUOVA/icona"
for f in cruscotto.py server.py cache_ia.py consumi_cr.py radiografia.py saggi.py agenti.py standard.py elenco.py riordino.py strumenti.py lab_registro.py lab_agenda.py bottoni.py piattaforma.py disponi.js apri_sessione.sh finestra.js nuova_finestra.swift avvio.swift; do cp "$QUI/$f" "$NUOVA/"; done
cp "$QUI/icona/"* "$NUOVA/icona/"
chmod +x "$NUOVA/apri_sessione.sh"
# programmi compilati: dal sorgente quando c'è il compilatore (niente binari scaricati eseguiti alla cieca)
if command -v swiftc >/dev/null 2>&1; then
  swiftc -O "$NUOVA/nuova_finestra.swift" -o "$NUOVA/nuova_finestra" || echo "nuova_finestra non compilata: 'nuova finestra' userà la finestra principale"
  swiftc -O "$NUOVA/avvio.swift" -o "$NUOVA/avvio" || { echo "Programma di avvio non compilato: installazione interrotta, nulla è cambiato."; exit 1; }
else
  echo "Compilatore Swift assente: uso i programmi compilati del pacchetto (Apple Silicon)."
  cp "$QUI/nuova_finestra" "$QUI/avvio" "$NUOVA/"; chmod +x "$NUOVA/nuova_finestra" "$NUOVA/avvio"
fi

# 2) l'app si prepara nella cartella nuova, prima di toccare quella esistente
osacompile -l JavaScript -s -o "$NUOVA/Cruscotto Daily.app" "$NUOVA/finestra.js"
cp "$NUOVA/icona/icona.icns" "$NUOVA/Cruscotto Daily.app/Contents/Resources/applet.icns"
# osacompile mette anche Assets.car con l'icona standard, che macOS preferisce: lo si toglie e si usa solo applet.icns
rm -f "$NUOVA/Cruscotto Daily.app/Contents/Resources/Assets.car"
/usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$NUOVA/Cruscotto Daily.app/Contents/Info.plist" 2>/dev/null || true
codesign --force --deep -s - "$NUOVA/Cruscotto Daily.app" || echo "ATTENZIONE: firma locale dell'app non riuscita; se macOS la blocca, apri con clic destro > Apri."

# 3) sostituzione: si ferma il servizio, si copiano i file preparati (i dati e la configurazione restano)
launchctl unload "$PLIST" 2>/dev/null || true
osascript -e 'quit app "Cruscotto Daily"' 2>/dev/null || true
mkdir -p "$DEST" "$HOME/Applications" "$HOME/Library/LaunchAgents"
APPNUOVA="$NUOVA/Cruscotto Daily.app"
rsync -a --exclude 'Cruscotto Daily.app' "$NUOVA/" "$DEST/"
[ -f "$DEST/reti.txt" ] || cp "$QUI/reti.txt" "$DEST/reti.txt"
[ -f "$DEST/aree.txt" ] || cp "$QUI/aree.txt" "$DEST/aree.txt"
[ -f "$DEST/copie.txt" ] || printf '# Cartella delle copie snelle giornaliere e settimanali delle sessioni (una riga). Vuota = nessuna copia.\n' > "$DEST/copie.txt"
[ -f "$DEST/backup.txt" ] || printf '# Cartella per la copia di ordine, "fatto", fissate e preferenze (una riga). Vuota = nessuna copia.\n' > "$DEST/backup.txt"
echo "$PORTA" > "$DEST/porta.txt"

# configurazione di partenza da una cartella di copie (facoltativo): CRUSCOTTO_DA=/percorso/della/cartella ./installa.command
if [ -n "$CRUSCOTTO_DA" ]; then
  for f in ordine.json fatti.json fissate.json personalizza.json attese.json proposte.json; do
    [ -f "$CRUSCOTTO_DA/$f" ] && "$PY" -c "import json,sys; json.load(open(sys.argv[1]))" "$CRUSCOTTO_DA/$f" 2>/dev/null \
      && cp "$CRUSCOTTO_DA/$f" "$DEST/$f" && cp "$CRUSCOTTO_DA/$f" "$DEST/$f.ultimo" && echo "Ripristinato $f da $CRUSCOTTO_DA"
  done
fi

# 4) servizio: launchd avvia "avvio", che avvia Python (il permesso Accessibilità si dà solo ad "avvio")
plutil -create xml1 "$PLIST"
plutil -insert Label -string com.dai.cruscotto "$PLIST"
plutil -insert ProgramArguments -array "$PLIST"
plutil -insert ProgramArguments.0 -string "$DEST/avvio" "$PLIST"
plutil -insert ProgramArguments.1 -string "$PY" "$PLIST"
plutil -insert ProgramArguments.2 -string "$DEST/server.py" "$PLIST"
plutil -insert EnvironmentVariables -dictionary "$PLIST"
plutil -insert EnvironmentVariables.CRUSCOTTO_PORTA -string "$PORTA" "$PLIST"
plutil -insert RunAtLoad -bool true "$PLIST"
plutil -insert KeepAlive -bool true "$PLIST"
plutil -insert StandardErrorPath -string "$DEST/server.err.log" "$PLIST"
plutil -lint "$PLIST" >/dev/null
launchctl load "$PLIST"

# 5) app: la vecchia va nel Cestino solo ora che la nuova è pronta
[ -d "$APP" ] && mv "$APP" "$HOME/.Trash/Cruscotto Daily $(date +%Y%m%d%H%M%S).app"
mv "$APPNUOVA" "$APP"
touch "$APP"

# 6) controllo: risponde proprio questa installazione?
OK=""
for i in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  [ "$(curl -s "http://127.0.0.1:$PORTA/chi" 2>/dev/null)" = "$DEST" ] && { OK=1; break; }
done
if [ -n "$OK" ]; then
  echo "OK: servizio attivo su http://127.0.0.1:$PORTA"
  "$PY" "$QUI/skill_laboratorio.py" installa "$DEST" "$PY" || echo "Skill «laboratorio» non installata: il cruscotto funziona lo stesso."
else
  echo "ATTENZIONE: il servizio non risponde (o sulla porta $PORTA c'è un altro programma). Vedi $DEST/server.err.log"
  exit 1
fi

echo
echo "Ultimo passo, una volta sola, per i pulsanti che dispongono e aprono le finestre:"
echo "Impostazioni di Sistema > Privacy e sicurezza > Accessibilità > + > aggiungi questo programma:"
echo "   $DEST/avvio"
echo "(non serve dare il permesso a python3)"
open "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility" || true
open "$APP"
echo "Fatto. Trascina 'Cruscotto Daily' da ~/Applications nel Dock se vuoi."
