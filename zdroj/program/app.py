"""Spuštění aplikace Popisky – okno (pywebview), jinak prohlížeč."""
import shutil
import sys
import threading
import time
import webbrowser
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent
sys.path.insert(0, str(PROGRAM))
from popisky import server as SRV  # noqa: E402
from popisky.server import OKNO, spust_server, spust_aktualizace_na_pozadi  # noqa: E402

# spustitelný soubor uvnitř Popisky.app – běží na pozadí, bez okna Terminálu, předává parametry
APP_SPOUSTEC = """#!/bin/bash
DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
mkdir -p "$DIR/.aktualizace"
exec /bin/bash "$DIR/.spoustec.sh" "$@" >> "$DIR/.aktualizace/aplikace.log" 2>&1 </dev/null
"""


def obnov_app_spoustec():
    p = PROGRAM.parent / "Popisky.app" / "Contents" / "MacOS" / "Popisky"
    try:
        if p.exists() and p.read_text() != APP_SPOUSTEC:
            tmp = p.with_suffix(".tmp")
            tmp.write_text(APP_SPOUSTEC)
            tmp.chmod(0o755)
            tmp.replace(p)
    except OSError:
        pass


def po_startu():
    """Úspěšný start: smaž značku nové verze (spouštěč by jinak vracel starou) a obnov spouštěč."""
    time.sleep(8)
    (PROGRAM / ".nova_verze").unlink(missing_ok=True)
    try:
        from popisky.uklid import uklid_po_startu
        uklid_po_startu()                 # stará verze programu, dokumentace exiftoolu, testy knihoven…
    except Exception:
        pass
    try:
        novy, stary = PROGRAM / "spoustec.sh", PROGRAM.parent / ".spoustec.sh"
        if novy.exists() and (not stary.exists() or stary.read_bytes() != novy.read_bytes()):
            tmp = stary.with_suffix(".tmp")
            shutil.copy(novy, tmp)
            tmp.chmod(0o755)
            tmp.replace(stary)
    except OSError:
        pass
    obnov_app_spoustec()
    spust_aktualizace_na_pozadi()


def velikost_okna(webview):
    """Zapamatovaná velikost a poloha okna, jinak asi 90 % obrazovky uprostřed."""
    from popisky import nastaveni as N
    n = N.nacti_nastaveni()
    try:
        scr = webview.screens[0]
        W, H = int(scr.width), int(scr.height)
    except Exception:
        W, H = 1440, 900
    try:
        sirka, vyska = int(n.get("OKNO_SIRKA") or 0), int(n.get("OKNO_VYSKA") or 0)
        x, y = int(n.get("OKNO_X") or -1), int(n.get("OKNO_Y") or -1)
    except (TypeError, ValueError):
        sirka = vyska = 0
        x = y = -1
    if not (940 <= sirka <= W + 50 and 640 <= vyska <= H + 50):
        sirka, vyska = max(1100, int(W * 0.9)), max(720, int(H * 0.9))
        sirka, vyska = min(sirka, W), min(vyska, H)
        x, y = -1, -1
    if not (0 <= x <= W - 200 and 0 <= y <= H - 100):
        x, y = max(0, (W - sirka) // 2), max(0, (H - vyska) // 2)
    return sirka, vyska, x, y


def hlidej_okno(w):
    """Při změně velikosti nebo posunu si okno zapamatuje (uloží se chvíli po poslední změně)."""
    from popisky import nastaveni as N
    stav = {}
    casovac = {"t": None}

    def uloz():
        for k, v in stav.items():
            N.nastav_hodnotu(k, int(v))

    def zmena(**kw):
        stav.update(kw)
        if casovac["t"]:
            casovac["t"].cancel()
        casovac["t"] = threading.Timer(1.0, uloz)
        casovac["t"].daemon = True
        casovac["t"].start()
    try:
        w.events.resized += lambda width, height: zmena(OKNO_SIRKA=width, OKNO_VYSKA=height)
        w.events.moved += lambda x, y: zmena(OKNO_X=x, OKNO_Y=y)
    except Exception:
        pass


def obnov_ikonu():
    """Nová ikona přijde s aktualizací jako program/ikona.png, ale Popisky.app má svou kopii (Popisky.icns),
    kterou dělá jen instalace. Když se ikona změní, přegeneruje ji (sips + iconutil) a dá Finderu/Docku vědět."""
    import hashlib
    import subprocess
    import tempfile
    png = PROGRAM / "ikona.png"
    app = PROGRAM.parent / "Popisky.app"
    icns = app / "Contents" / "Resources" / "Popisky.icns"
    znacka = PROGRAM.parent / ".aktualizace" / "ikona.sha"
    try:
        if not png.exists() or not icns.parent.exists():
            return
        h = hashlib.sha256(png.read_bytes()).hexdigest()
        if icns.exists() and znacka.exists() and znacka.read_text().strip() == h:
            return
        with tempfile.TemporaryDirectory() as td:
            sada = Path(td) / "Popisky.iconset"
            sada.mkdir()
            for v in (16, 32, 128, 256, 512):
                for nas, jm in ((1, f"icon_{v}x{v}.png"), (2, f"icon_{v}x{v}@2x.png")):
                    subprocess.run(["sips", "-z", str(v * nas), str(v * nas), str(png), "--out", str(sada / jm)],
                                   capture_output=True, timeout=60, check=True)
            subprocess.run(["iconutil", "-c", "icns", str(sada), "-o", str(icns)], capture_output=True, timeout=60, check=True)
        subprocess.run(["touch", str(app)], capture_output=True, timeout=10)        # Finder si ikonu načte znovu
        try:
            from AppKit import NSImage, NSWorkspace
            NSWorkspace.sharedWorkspace().noteFileSystemChanged_(str(app))
            obr = NSImage.alloc().initWithContentsOfFile_(str(icns))
            if obr is not None:
                from PyObjCTools import AppHelper
                from AppKit import NSApplication
                AppHelper.callAfter(lambda: NSApplication.sharedApplication().setApplicationIconImage_(obr))
        except Exception:
            pass
        znacka.parent.mkdir(parents=True, exist_ok=True)
        znacka.write_text(h)
    except Exception:
        pass                           # ikona je kosmetika – program kvůli ní nikdy nespadne


def zapni_gesta(w):
    """Gesto „zpět / vpřed“ přejetím (Magic Mouse, trackpad) jako v Safari: WKWebView ho umí, jen ho
    pywebview nezapíná. Okno si vede historii stránek (history.pushState), přejetí zpět se vrátí o krok."""
    def po_nacteni():
        try:
            from webview.platforms.cocoa import BrowserView
            from PyObjCTools import AppHelper
            bv = BrowserView.instances.get(w.uid)
            if bv is None:
                return

            def nastav():
                try:
                    bv.webview.setAllowsBackForwardNavigationGestures_(True)
                except Exception:
                    pass
            AppHelper.callAfter(nastav)
        except Exception:
            pass                       # jiný systém / starší pywebview – program funguje i bez gest
    try:
        w.events.loaded += po_nacteni
    except Exception:
        pass


def vypni_opravy_pri_psani():
    """Okno na Macu: macOS nenabízí při psaní opravy ani velká písmena („kalu“ → bublina „Kalu“).
    Hodnoty platí jen pro tento běh (NSArgumentDomain) – nastavení macOS ani jiných programů se nemění.
    Musí proběhnout před vytvořením okna: WebKit si je přečte jen jednou. Totéž hlídá i stránka (ui/index.html)."""
    try:
        from Foundation import NSUserDefaults, NSArgumentDomain
        d = NSUserDefaults.standardUserDefaults()
        hodnoty = dict(d.volatileDomainForName_(NSArgumentDomain) or {})
        hodnoty.update({"WebAutomaticSpellingCorrectionEnabled": False, "NSAutomaticSpellingCorrectionEnabled": False,
                        "NSAutomaticCapitalizationEnabled": False, "NSAutomaticInlinePredictionEnabled": False})
        d.removeVolatileDomainForName_(NSArgumentDomain)
        d.setVolatileDomain_forName_(hodnoty, NSArgumentDomain)
    except Exception:
        pass                           # starší macOS / jiný systém – zůstává ochrana ve stránce


def main():
    srv, port = spust_server(next((int(a) for a in sys.argv[1:] if a.isdigit()), 0))
    from popisky import kontrola as _K
    _K.ZAPIS["na_pozadi"] = True              # Kontrola: zápis do fotek na pozadí – okno nečeká na disk / NAS
    try:                                      # soubory pro PM (export/Code replacements) aktuální hned po startu
        from popisky.pm import obnov_cr_pozdeji
        obnov_cr_pozdeji(10.0)
    except Exception:
        pass
    url = f"http://127.0.0.1:{port}/?k={SRV.SPUSTECI_KLIC}"
    threading.Thread(target=po_startu, daemon=True).start()
    try:
        import webview
    except Exception:
        webview = None
    if webview is not None and "--prohlizec" not in sys.argv:
        if sys.platform == "darwin":
            vypni_opravy_pri_psani()
        sirka, vyska, x, y = velikost_okna(webview)
        w = webview.create_window("Popisky", url, width=sirka, height=vyska, x=x, y=y, min_size=(940, 640),
                                  background_color="#E9EEF6")
        OKNO["window"] = w
        hlidej_okno(w)
        if sys.platform == "darwin":
            zapni_gesta(w)
            threading.Thread(target=obnov_ikonu, daemon=True).start()
        webview.start()
        try:                                   # dopsat do fotek, co ještě čeká (Kontrola zapisuje na pozadí)
            from popisky import kontrola as _K
            _K.pockej_na_zapis(120)
        except Exception:
            pass
        SRV.sdileni_pri_zavreni()          # okno zavřené → nahrát poslední změny pro kolegy
    else:
        # režim prohlížeče: program běží na pozadí a sám se ukončí, když zavřeš kartu (stránka se pravidelně hlásí)
        print(f"Popisky běží na {url}")
        webbrowser.open(url)
        start = time.time()
        try:
            while True:
                time.sleep(10)
                posledni = SRV.POSLEDNI_ZNAMKA or start
                limit = 90 if SRV.POSLEDNI_ZNAMKA else 300
                if time.time() - posledni > limit and not SRV.ULOHA.bezi and not SRV.SYNC.bezi:
                    break
        except KeyboardInterrupt:
            pass
        try:
            from popisky import kontrola as _K
            _K.pockej_na_zapis(120)
        except Exception:
            pass
        SRV.sdileni_pri_zavreni()
    srv.shutdown()


if __name__ == "__main__":
    main()
