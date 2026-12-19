"""Diagnostika pro podporu: deník chyb (s celým výpisem) a export jednoho .zip souboru,
který fotograf pošle vývojáři. Neobsahuje přístupové klíče ani tokeny; fotky jen na vyžádání a zmenšené."""
import io
import json
import os
import platform
import re
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

from . import nastaveni as N

DENIK = N.KOREN / ".aktualizace" / "denik.log"
MAX_DENIK = 2 * 1024 * 1024
_ZAMEK = threading.Lock()
TAJNE = re.compile(r"TOKEN|KLIC|KLÍČ|HESLO|SECRET|PAT\b|PASSWORD|KEY", re.I)
TOKENY = re.compile(r"(github_pat_|ghp_|gho_|ghs_)[A-Za-z0-9_]{10,}")


def _ted():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def zapis(text):
    """Řádek do deníku (nikdy nevyhodí výjimku)."""
    try:
        with _ZAMEK:
            DENIK.parent.mkdir(parents=True, exist_ok=True)
            if DENIK.exists() and DENIK.stat().st_size > MAX_DENIK:
                DENIK.replace(DENIK.with_suffix(".log.1"))
            with DENIK.open("a", encoding="utf-8") as f:
                f.write(f"[{_ted()}] {TOKENY.sub('***', str(text))}\n")
    except Exception:
        pass


def zapis_vyjimku(kontext, e=None):
    if e is not None and e.__traceback__ is not None:
        tb = "".join(traceback.format_exception(type(e), e, e.__traceback__))
    else:
        tb = traceback.format_exc()
        if tb.strip() == "NoneType: None":
            tb = f"{type(e).__name__}: {e}" if e is not None else ""
    zapis(f"CHYBA – {kontext}\n{tb.rstrip()}")


def _verze(modul):
    try:
        m = __import__(modul)
        return getattr(m, "__version__", "?")
    except Exception as e:  # noqa: BLE001
        return f"chybí ({type(e).__name__})"


def system_info():
    from . import aktualizace as A
    from . import dresy
    info = {
        "cas": _ted(),
        "verze_programu": A.verze_programu(),
        "macos": platform.mac_ver()[0] or None,
        "platforma": platform.platform(),
        "procesor": platform.machine(),
        "jader": os.cpu_count(),
        "python": sys.version.split()[0],
        "opencv": _verze("cv2"),
        "numpy": _verze("numpy"),
        "pyobjc": _verze("objc"),
        "vision_dostupne": dresy.DOSTUPNE,
        "vision_chyba_importu": dresy.CHYBA,
        "vision_stav": dict(dresy.STAV),
        "jazyk": N.nacti_nastaveni().get("JAZYK"),
    }
    try:
        info["pamet_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30, 1)
    except (ValueError, OSError, AttributeError):
        pass
    try:
        import shutil
        info["volne_misto_gb"] = round(shutil.disk_usage(N.KOREN).free / 2 ** 30, 1)
    except OSError:
        pass
    try:
        from . import modely as M
        info["modely"] = {k: M.aktivni(k).get("id") if M.aktivni(k) else None for k in ("detektor", "tvare")}
    except Exception as e:  # noqa: BLE001
        info["modely"] = f"chyba: {e}"
    return info


def _nastaveni_bez_tajnosti():
    n = dict(N.nacti_nastaveni())
    return {k: ("***" if TAJNE.search(k) else TOKENY.sub("***", str(v)) if isinstance(v, str) else v) for k, v in n.items()}


def _prehled_databaze():
    vysledek = {"skupiny": {}, "osob": 0, "fotek": 0}
    try:
        if N.TVARE.exists():
            for skup in N.TVARE.iterdir():
                if not skup.is_dir():
                    continue
                osob = [o for o in skup.iterdir() if o.is_dir()]
                fotek = sum(1 for o in osob for f in o.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png"))
                vysledek["skupiny"][skup.name] = {"osob": len(osob), "fotek": fotek}
                vysledek["osob"] += len(osob)
                vysledek["fotek"] += fotek
    except OSError as e:
        vysledek["chyba"] = str(e)
    return vysledek


def _problemove(vysledky, slozka):
    """Fotky s chybou nebo bez nalezené tváře (k přiložení), nejvýš 10."""
    out = []
    for v in vysledky or []:
        if len(out) >= 10:
            break
        bez_tvare = v.get("kontrola") and not v.get("osob")
        if not (v.get("chyba") or bez_tvare):
            continue
        p = Path(v["cesta"]) if v.get("cesta") else (Path(slozka) / v["soubor"] if slozka and v.get("soubor") else None)
        if p and p.exists():
            out.append((p, "chyba" if v.get("chyba") else "bez tváře"))
    return out


def export(vysledky=None, log=None, slozka=None, s_fotkami=False, cil_slozka=None):
    """Vytvoří Popisky-diagnostika-<čas>.zip a vrátí jeho cestu."""
    import cv2
    cil_slozka = Path(cil_slozka or (N.KOREN / "export"))
    cil_slozka.mkdir(parents=True, exist_ok=True)
    cil = cil_slozka / f"Popisky-diagnostika-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    js = lambda o: json.dumps(o, ensure_ascii=False, indent=1, default=str)
    with zipfile.ZipFile(cil, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("CTI_ME.txt", "Diagnostika programu Popisky pro vývojáře. Neobsahuje přístupové klíče ani tokeny.\n"
                                 "system.json – Mac a verze; deník.log – chyby s celým výpisem; posledni_beh.json – poslední zpracování;\n"
                                 "nastaveni.json, popisky/, soupisky/, databaze.json; fotky/ – jen když jsi to povolil.\n")
        z.writestr("system.json", js(system_info()))
        z.writestr("nastaveni.json", js(_nastaveni_bez_tajnosti()))
        z.writestr("databaze.json", js(_prehled_databaze()))
        for slozka_zdroj, nazev in ((N.AKCE, "popisky"), (N.SOUPISKY, "soupisky")):
            try:
                for f in sorted(Path(slozka_zdroj).glob("*"))[:200]:
                    if f.is_file() and f.stat().st_size < 512 * 1024:
                        z.write(f, f"{nazev}/{f.name}")
            except OSError:
                pass
        for d in (DENIK.with_suffix(".log.1"), DENIK):
            if d.exists():
                z.writestr(f"denik{'_starsi' if d.name.endswith('.1') else ''}.log",
                           TOKENY.sub("***", d.read_text(encoding="utf-8", errors="replace")))
        z.writestr("posledni_beh.json", js({"slozka": str(slozka) if slozka else None, "log": log or [],
                                             "vysledky": [{k: v for k, v in r.items() if k != "nahled"} for r in (vysledky or [])]}))
        try:
            from . import synchronizace as SY
            nas = SY.nastaveni()
            z.writestr("sdileni.json", js({"repo": nas.get("repo"), "jmeno": nas.get("jmeno"),
                                            "stav": {k: v for k, v in SY.nacti_stav().items()
                                                     if k in ("posledni", "chyba", "posledni_pokus", "info_format")}}))
        except Exception as e:  # noqa: BLE001
            z.writestr("sdileni.json", js({"chyba": str(e)}))
        if s_fotkami:
            from .tvare import TvarovyModel
            from . import dresy
            try:
                model = TvarovyModel()
            except Exception as e:  # noqa: BLE001
                model = None
                zapis_vyjimku("diagnostika – model", e)
            rozbor = {}
            for p, duvod in _problemove(vysledky, slozka):
                try:
                    img = cv2.imread(str(p))
                    if img is None:
                        rozbor[p.name] = {"duvod": duvod, "chyba": "nejde načíst"}
                        continue
                    r = {"duvod": duvod}
                    if model:
                        r["tvare"] = model.diagnostika(img)
                    dresy.reset_stavu() if dresy.STAV["vypnuto"] else None
                    r["postavy"] = [[round(float(v)) for v in b] for b in dresy.najdi_postavy(img)] if dresy.DOSTUPNE else "Vision nedostupné"
                    r["vision_stav"] = dict(dresy.STAV)
                    rozbor[p.name] = r
                    h, w = img.shape[:2]
                    s = min(1.0, 1600 / max(h, w))
                    male = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
                    ok, buf = cv2.imencode(".jpg", male, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    if ok:
                        z.writestr(f"fotky/{p.stem}.jpg", buf.tobytes())
                except Exception as e:  # noqa: BLE001
                    rozbor[p.name] = {"duvod": duvod, "chyba": f"{type(e).__name__}: {e}",
                                      "vypis": traceback.format_exc()}
            z.writestr("fotky/rozbor.json", js(rozbor))
    zapis(f"Vytvořena diagnostika {cil.name}")
    return cil
