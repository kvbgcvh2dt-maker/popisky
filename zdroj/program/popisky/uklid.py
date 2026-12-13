"""Úklid místa na disku a přehled, co kolik zabírá.

Maže jen věci, které program sám vytvořil a už nepotřebuje:
  - program_stara / program_vadna (záloha předchozí verze – po úspěšném startu nové verze zbytečná),
  - dokumentaci a testy exiftoolu (html, t),
  - testy knihoven numpy a nepoužívané kaskády OpenCV v prostředí Pythonu,
  - příliš velké logy (ponechá konec).
Fotky, databázi, zálohy ani popisky nikdy nemaže.
"""
import shutil
import time
from pathlib import Path

from . import nastaveni as N

MAX_LOG = 2 * 1024 * 1024


def velikost(p: Path) -> int:
    if not p.exists() or p.is_symlink():
        return 0
    if p.is_file():
        return p.stat().st_size
    celkem = 0
    for f in p.rglob("*"):
        try:
            if f.is_file() and not f.is_symlink():
                celkem += f.stat().st_size
        except OSError:
            pass
    return celkem


def _uvnitr(p: Path, koren: Path) -> bool:
    try:
        return not p.is_symlink() and koren.resolve() in p.resolve().parents
    except OSError:
        return False


def _smaz(p: Path, koren: Path) -> int:
    """Smaže soubor/složku jen uvnitř daného kořene (nikdy nesleduje odkazy)."""
    if not p.exists() or not _uvnitr(p, koren):
        return 0
    v = velikost(p)
    if p.is_dir():
        shutil.rmtree(p, ignore_errors=True)
    else:
        p.unlink(missing_ok=True)
    return v


def kandidati():
    """Seznam (cesta, kořen), které lze bezpečně smazat."""
    k = N.KOREN
    out = []
    # předchozí verze programu – jen když aktuální verze už úspěšně naběhla
    if not (N.PROGRAM / ".nova_verze").exists():
        out += [(k / "program_stara", k), (k / "program_vadna", k)]
    et = k / ".nastroje" / "exiftool"
    out += [(et / "html", et), (et / "t", et)]
    prost = k / ".prostredi"
    for sp in prost.glob("lib/python3*/site-packages"):
        for t in sp.glob("numpy/**/tests"):
            out.append((t, sp))
        data = sp / "cv2" / "data"
        out += [(x, sp) for x in data.glob("*.xml")]
    return out


def zkrat_logy():
    usetreno = 0
    for log in (N.KOREN / ".aktualizace").glob("*.log"):
        try:
            v = log.stat().st_size
            if v > MAX_LOG:
                with log.open("rb") as f:
                    f.seek(-MAX_LOG // 2, 2)
                    konec = f.read()
                tmp = log.with_suffix(".tmp")
                tmp.write_bytes(konec)
                tmp.replace(log)
                usetreno += v - len(konec)
        except OSError:
            pass
    return usetreno


def uklid():
    """Provede úklid, vrátí počet uvolněných bajtů."""
    usetreno = 0
    for p, koren in kandidati():
        try:
            usetreno += _smaz(p, koren)
        except OSError:
            pass
    usetreno += zkrat_logy()
    return usetreno


def uklid_po_startu():
    try:
        b = uklid()
        if b:
            N.KOREN.joinpath(".aktualizace").mkdir(exist_ok=True)
            with (N.KOREN / ".aktualizace" / "aplikace.log").open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Úklid: uvolněno {b / 1e6:.1f} MB\n")
    except Exception:
        pass


def prehled():
    """Co kolik zabírá (bajty) – pro Nastavení → Místo na disku."""
    k = N.KOREN
    from .kontrola import KE_SMAZANI
    from .zaloha import SLOZKA as ZALOHY
    polozky = [
        ("program", velikost(N.PROGRAM)),
        ("prostredi", velikost(k / ".prostredi")),
        ("nastroje", velikost(k / ".nastroje")),
        ("databaze", velikost(N.DATABAZE)),
        ("zalohy", velikost(ZALOHY)),
        ("hotovo", velikost(N.HOTOVO)),
        ("export", velikost(k / "export")),
        ("ke_smazani", velikost(KE_SMAZANI)),
        ("ostatni", velikost(k / ".aktualizace") + velikost(k / "program_stara") + velikost(k / "program_vadna")
         + velikost(k / "program_nova")),
    ]
    uvolnitelne = sum(velikost(p) for p, _k in kandidati())
    return {"polozky": [{"co": c, "b": b} for c, b in polozky], "celkem": sum(b for _c, b in polozky),
            "uvolnitelne": uvolnitelne}
