#!/bin/bash
# Spouštěč aplikace Popisky: před startem nasadí připravenou aktualizaci programu
# a když nová verze nenaběhne, automaticky vrátí tu předchozí.
KOREN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$KOREN/.prostredi/bin/python"
LOG="$KOREN/.aktualizace/spoustec.log"
mkdir -p "$KOREN/.aktualizace"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

zaloguj() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

navrat() {
  zaloguj "Nová verze selhala – vracím předchozí."
  rm -rf "$KOREN/program_vadna"
  mv "$KOREN/program" "$KOREN/program_vadna"
  mv "$KOREN/program_stara" "$KOREN/program"
}

# 1) nasazení připravené aktualizace (program_nova -> program)
if [ -f "$KOREN/program_nova/app.py" ] && [ -f "$KOREN/program_nova/verze.txt" ]; then
  zaloguj "Nasazuji verzi $(cat "$KOREN/program_nova/verze.txt")"
  rm -rf "$KOREN/program_stara"
  mv "$KOREN/program" "$KOREN/program_stara" && mv "$KOREN/program_nova" "$KOREN/program"
  if [ ! -f "$KOREN/program/app.py" ] && [ -d "$KOREN/program_stara" ]; then
    # audit 8 S: výměna se nepovedla (program chybí) -> hned vrátit předchozí verzi, jinak by se nespustilo nic
    zaloguj "Výměna programu selhala – vracím předchozí."
    rm -rf "$KOREN/program"
    mv "$KOREN/program_stara" "$KOREN/program"
  elif [ ! -d "$KOREN/program_stara" ]; then
    zaloguj "Výměna programu selhala – zůstává dosavadní verze."
  else
    touch "$KOREN/program/.nova_verze"
    if ! cmp -s "$KOREN/program/requirements.txt" "$KOREN/program_stara/requirements.txt"; then
      zaloguj "Instaluji knihovny"
      if ! uv pip install --python "$PY" -r "$KOREN/program/requirements.txt" >> "$LOG" 2>&1; then
        navrat
      fi
    fi
  fi
fi

# 2) start
"$PY" "$KOREN/program/app.py" "$@"
rc=$?

# 3) nová verze nenaběhla (marker .nova_verze smaže až úspěšný start) -> návrat
if [ $rc -ne 0 ] && [ -f "$KOREN/program/.nova_verze" ] && [ -d "$KOREN/program_stara" ]; then
  navrat
  exec "$PY" "$KOREN/program/app.py" "$@"
fi
exit $rc
