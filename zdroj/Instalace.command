#!/bin/bash
# Jednorázová instalace aplikace Popisky (macOS, Apple Silicon i Intel)
set -e
cd "$(dirname "$0")"
KOREN="$(pwd)"
echo "== Instalace Popisky =="
echo "Složka: $KOREN"

# 1) uv – správce Pythonu (nainstaluje se do ~/.local/bin, nic nemění v systému)
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "-> Stahuji uv (správce Pythonu)…"
  curl --proto '=https' --tlsv1.2 -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

# 2) Python a knihovny
echo "-> Připravuji Python 3.12 a knihovny (první instalace může trvat pár minut)…"
# prostředí je mimo složku program/, aby ho aktualizace programu nesmazala
uv venv ".prostredi" --python 3.12 --allow-existing
uv pip install --python ".prostredi/bin/python" -r program/requirements.txt

# 3) exiftool (zápis metadat)
if [ ! -f .nastroje/exiftool/exiftool ] && ! command -v exiftool >/dev/null 2>&1; then
  echo "-> Stahuji exiftool…"
  VER="$(curl --proto '=https' --tlsv1.2 -fsSL https://exiftool.org/ver.txt | tr -d '[:space:]')"
  if ! printf '%s' "$VER" | grep -Eq '^[0-9]+\.[0-9]+$'; then echo "!! Neplatná verze exiftoolu – instalace zastavena."; exit 1; fi
  TMP="$(mktemp -d)"
  curl --proto '=https' --tlsv1.2 -fsSL -o "$TMP/et.tgz" "https://exiftool.org/Image-ExifTool-$VER.tar.gz" \
    || curl --proto '=https' --tlsv1.2 -fsSL -o "$TMP/et.tgz" "https://sourceforge.net/projects/exiftool/files/Image-ExifTool-$VER.tar.gz/download"
  # kontrolní součet z oficiálního seznamu exiftool.org
  OCEK="$(curl --proto '=https' --tlsv1.2 -fsSL https://exiftool.org/checksums.txt | grep -E "SHA2-256\(Image-ExifTool-$VER\.tar\.gz\)" | awk '{print $NF}')"
  SKUT="$(shasum -a 256 "$TMP/et.tgz" | awk '{print $1}')"
  if [ -z "$OCEK" ] || [ "$OCEK" != "$SKUT" ]; then echo "!! exiftool nesouhlasí s kontrolním součtem – instalace zastavena."; rm -rf "$TMP"; exit 1; fi
  tar -xzf "$TMP/et.tgz" -C "$TMP"
  mkdir -p .nastroje && rm -rf .nastroje/exiftool && mv "$TMP/Image-ExifTool-$VER" .nastroje/exiftool
  rm -rf "$TMP"
fi
# úspora místa: dokumentace a testy exiftoolu, testy knihoven a nepoužívané soubory OpenCV
rm -rf .nastroje/exiftool/html .nastroje/exiftool/t
find .prostredi/lib -type d -path "*numpy*" -name tests -prune -exec rm -rf {} + 2>/dev/null
find .prostredi/lib -path "*cv2/data/*.xml" -delete 2>/dev/null
rm -rf program_stara program_vadna

# 4) Aplikace Popisky.app s ikonou
echo "-> Vytvářím aplikaci Popisky.app…"
APP="$KOREN/Popisky.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp program/spoustec.sh .spoustec.sh && chmod +x .spoustec.sh
cat > "$APP/Contents/MacOS/Popisky" <<'SH'
#!/bin/bash
DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
mkdir -p "$DIR/.aktualizace"
exec /bin/bash "$DIR/.spoustec.sh" "$@" >> "$DIR/.aktualizace/aplikace.log" 2>&1 </dev/null
SH
chmod +x "$APP/Contents/MacOS/Popisky"
cat > "$APP/Contents/Info.plist" <<'PL'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Popisky</string>
  <key>CFBundleDisplayName</key><string>Popisky</string>
  <key>CFBundleIdentifier</key><string>cz.lukaskabon.popisky</string>
  <key>CFBundleExecutable</key><string>Popisky</string>
  <key>CFBundleIconFile</key><string>Popisky</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>2.0.15</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSHumanReadableCopyright</key><string>© 2026 Lukáš Kaboň · info@lukaskabon.cz</string>
</dict></plist>
PL
ICONSET="$(mktemp -d)/Popisky.iconset"; mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s program/ikona.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) program/ikona.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/Popisky.icns" || true

# 5) odblokovat stažené soubory (Gatekeeper)
xattr -dr com.apple.quarantine "$KOREN" 2>/dev/null || true
chmod +x "$KOREN"/*.command 2>/dev/null || true

# 6) kontrola
".prostredi/bin/python" - <<'PY'
import sys; sys.path.insert(0, "program")
from popisky import dresy, nastaveni
from popisky.tvare import TvarovyModel
from popisky.metadata import ExifTool
nastaveni.vytvor_slozky()
TvarovyModel(); e = ExifTool(); e.zavri()
print("   rozpoznávání tváří: OK")
print("   čísla dresů (Apple Vision):", "OK" if dresy.DOSTUPNE else dresy.CHYBA)
print("   exiftool: OK")
from popisky import aktualizace
print("   ověřování aktualizací:", "OK" if aktualizace.KLIC.exists() else "chybí klíč")
PY
echo
echo "== Hotovo. Aplikaci spustíš dvojklikem na Popisky.app (můžeš ji přetáhnout do Docku). =="
open -R "$APP" 2>/dev/null || true
echo "Toto okno se za 8 s samo zavře."
sleep 8
(sleep 1; osascript -e 'tell application "Terminal" to close (every window whose name contains "Instalace")' >/dev/null 2>&1) &
exit 0
