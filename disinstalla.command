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
# skill «laboratorio»: solo se è quella messa dal cruscotto e nessuno l'ha modificata
SK="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/laboratorio"
if [ -f "$SK/origine-cruscotto-daily.txt" ]; then
  IMP="$(shasum -a 256 "$SK/SKILL.md" 2>/dev/null | cut -c1-64)"
  if [ ! -L "$SK" ] && [ -n "$IMP" ] && grep -qx "$IMP" "$SK/origine-cruscotto-daily.txt" && [ -z "$(ls -A "$SK" | grep -v -x -e SKILL.md -e origine-cruscotto-daily.txt -e .DS_Store)" ]; then
    sposta "$SK" "skill-laboratorio-$ORA"
  else
    echo "Skill «laboratorio» modificata: la lascio in $SK"
  fi
fi
echo
if [ $ERR -eq 0 ]; then
  echo "Cruscotto Daily rimosso (spostato nel Cestino)."
else
  echo "Rimozione INCOMPLETA: vedi le righe sopra."
fi
echo "Se avevi dato il permesso Accessibilità ad 'avvio' (o a python3 nelle versioni precedenti), puoi toglierlo da"
echo "Impostazioni di Sistema > Privacy e sicurezza > Accessibilità."
exit $ERR
