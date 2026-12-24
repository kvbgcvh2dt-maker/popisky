"""Společné přípravky: izolovaná kopie programu v /tmp/ptest a vyčištění dat před každým testem."""
import shutil, sys, os
from pathlib import Path
import pytest

ZDROJ = Path(os.environ.get("PZDROJ", "/home/claude/Popisky"))   # PZDROJ = vlastní kopie programu (audit)
KOPIE = Path(os.environ.get("PTEST", "/tmp/ptest")) / "Popisky"   # PTEST = vlastní složka pro souběžné běhy
DATA = Path("/home/claude/testdata")
DL = Path("/home/claude/dl")

if KOPIE.parent.exists():
    shutil.rmtree(KOPIE.parent)
shutil.copytree(ZDROJ, KOPIE, ignore=shutil.ignore_patterns("__pycache__", ".venv"))
NASTAVENI_PUVODNI = (KOPIE / "nastaveni.txt").read_text(encoding="utf-8")
sys.path.insert(0, str(KOPIE / "program"))

from popisky import nastaveni as N  # noqa: E402
from popisky import server as _server_mod  # noqa: E402
_server_mod.VYZADOVAT_SPUSTECI_KLIC = False   # stránku otevírají testy přímo; ochranu ověřuje test_71
from popisky import i18n  # noqa: E402


@pytest.fixture(autouse=True)
def cisto():
    for d in (N.TVARE, N.SOUPISKY, N.NAUCENE, N.MEZIPAMET, N.AKCE, N.HOTOVO, N.VSTUP,
              N.DATABAZE / "kos", N.DATABAZE / "historie_soupisek", N.KOREN / "export", N.KOREN / "modely", N.KOREN / ".aktualizace",
              N.KOREN / "program_nova", N.KOREN / "Zálohy", N.KOREN / "Ke smazání"):
        if d.exists():
            shutil.rmtree(d)
    N.NASTAVENI_SOUBOR.write_text(NASTAVENI_PUVODNI, encoding="utf-8")
    N.nastav_hodnotu("AKTUALIZACE_URL", "")          # testy nesmí sahat na skutečný GitHub
    N.nastav_hodnotu("SDILENI_REPO", "")
    N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())   # okno novinek testuje test_21
    N.nastav_hodnotu("MOJE_DOTAZ", "ano")        # jednorázové okno „Tvoje údaje“ testuje test_30
    N.nastav_hodnotu("JAZYK_POPISKU_DOTAZ", "ano")  # jednorázový dotaz na jazyk popisků testuje test_31
    for f in (N.KOREN / "muj_popisek.json", N.KOREN / ".sdileni_klic", N.KOREN / ".spravce_klic"):
        f.unlink(missing_ok=True)
    i18n.nastav_jazyk("cs")
    N.vytvor_slozky()
    yield
    # úlohy na pozadí (popis, učení, synchronizace, přepočet) musí doběhnout, než začne další test
    import time as _t
    from popisky import server as _srv, kontrola as _K
    _srv.ULOHA.stop = True
    _srv._SMYCKA += 1          # sdílení na pozadí ze serveru tohoto testu skončí (nesmí sahat do dalších testů)
    from popisky import historie_soupisek as _hs
    shutil.rmtree(_hs.SLOZKA, ignore_errors=True)
    for _kolo in range(2):     # dvakrát: vlákno, které se právě rozbíhalo, stihne nastavit SYNC.bezi
        for _ in range(int(__import__('os').environ.get('CEKANI','1200'))):
            if not (_srv.ULOHA.bezi or _srv.SYNC.bezi or _K.PREPOCET["bezi"]):
                break
            _t.sleep(0.1)
        _t.sleep(0.05)
    _srv.ULOHA.stop = False


def osoba(jmeno, skupina, *fotky, popis="", strana=""):
    from popisky.databaze import zapis_info
    d = N.TVARE / skupina / jmeno
    d.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(fotky):
        shutil.copy(f, d / f"{i}{Path(f).suffix}")
    if popis or strana:
        zapis_info(d, {"strana": strana, "popisy": {"cs": popis} if popis else {}, "jmena": {}})
    return d


def akce(nazev="test", **kw):
    a = N.Akce(nazev=nazev, **kw)
    N.uloz_akci(a, N.AKCE / f"{nazev}.txt")
    return N.nacti_akci(N.AKCE / f"{nazev}.txt")


def do_vstupu(*fotky, jmena=None):
    out = []
    for i, f in enumerate(fotky):
        cil = N.VSTUP / (jmena[i] if jmena else Path(f).name)
        shutil.copy(f, cil)
        out.append(cil)
    return out


def meta(soubor):
    try:                                   # Kontrola může zapisovat do fotek na pozadí – nejdřív dopsat
        from popisky import kontrola as _K
        _K.pockej_na_zapis(60)
    except Exception:
        pass
    from popisky.metadata import ExifTool
    et = ExifTool()
    try:
        return et.precti(soubor)
    finally:
        et.zavri()


def hlavicky_aplikace(zmena=True):
    """Hlavičky, které posílá okno aplikace (cookie relace + klíč). Testy API je musí posílat taky."""
    from popisky import server
    h = {"Cookie": f"popisky={server.TOKEN}"}
    if zmena:
        h.update({"X-Popisky-Token": server.TOKEN, "Content-Type": "application/json"})
    return h
