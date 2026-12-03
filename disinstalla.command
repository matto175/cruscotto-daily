#!/bin/bash
# Cruscotto Daily | disinstallazione: ferma il servizio e sposta nel Cestino app, programma e impostazione di avvio.
# Non tocca i dati di Claude. Dice con chiarezza cosa non è riuscito.
ORA="$(date +%Y%m%d%H%M%S)"
ERR=0
sposta() {  # sposta nel Cestino con un nome che non esiste già
  [ -e "$1" ] || return 0
  mv "$1" "$HOME/.Trash/$2" || { echo "NON riuscito: spostare $1 nel Cestino"; ERR=1; }
}
osascript -e 'quit app "Cruscotto Daily"' 2>/dev/null
launchctl unload "$HOME/Library/LaunchAgents/com.dai.cruscotto.plist" 2>/dev/null
sleep 1
if launchctl list | grep -q com.dai.cruscotto; then echo "NON riuscito: fermare il servizio com.dai.cruscotto"; ERR=1; fi
sposta "$HOME/Library/LaunchAgents/com.dai.cruscotto.plist" "com.dai.cruscotto-$ORA.plist"
sposta "$HOME/Applications/Cruscotto Daily.app" "Cruscotto Daily $ORA.app"
sposta "$HOME/dai-tools/cruscotto" "cruscotto-$ORA"
echo
if [ $ERR -eq 0 ]; then
  echo "Cruscotto Daily rimosso (spostato nel Cestino)."
else
  echo "Rimozione INCOMPLETA: vedi le righe sopra."
fi
echo "Se avevi dato il permesso Accessibilità ad 'avvio' (o a python3 nelle versioni precedenti), puoi toglierlo da"
echo "Impostazioni di Sistema > Privacy e sicurezza > Accessibilità."
exit $ERR
