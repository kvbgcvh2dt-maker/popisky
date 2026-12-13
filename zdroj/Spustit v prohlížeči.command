#!/bin/bash
# Záložní spuštění v prohlížeči (když by nešlo okno Popisky.app).
# Program poběží na pozadí – okno Terminálu se hned zavře a program se ukončí sám, když zavřeš kartu prohlížeče.
cd "$(dirname "$0")" || exit 1
[ -f .spoustec.sh ] || cp program/spoustec.sh .spoustec.sh
mkdir -p .aktualizace
if [ -d Popisky.app ]; then
  open -n -a "$PWD/Popisky.app" --args --prohlizec
else
  nohup /bin/bash .spoustec.sh --prohlizec >> .aktualizace/aplikace.log 2>&1 </dev/null &
  disown
fi
(sleep 1; osascript -e 'tell application "Terminal" to close (every window whose name contains "Spustit v prohl")' >/dev/null 2>&1) &
exit 0
