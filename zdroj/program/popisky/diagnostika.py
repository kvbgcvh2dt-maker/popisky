"""Diagnostika pro podporu: deník chyb (s celým výpisem) a export jednoho .zip souboru,
který fotograf pošle vývojáři. Neobsahuje přístupové klíče ani tokeny. Problémové fotky (zmenšené) se přikládají vždy."""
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


OZNACENE = DENIK.parent / "diag_fotky.json"
MAX_FOTEK = 12
OZNACENE_DNU = 7            # starší označení už k novému hlášení nepatří
POSLEDNI_BEH = DENIK.parent / "posledni_beh.json"


def oznac_fotku(cesta):
    """Fotka, kterou fotograf v Kontrole poslal do diagnostiky (přiloží se přednostně). Vrátí počet označených."""
    try:
        sez = json.loads(OZNACENE.read_text(encoding="utf-8"))
    except Exception:
        sez = []
    cesta = str(cesta)
    if cesta not in sez:
        sez.append(cesta)
    sez = sez[-20:]
    OZNACENE.parent.mkdir(parents=True, exist_ok=True)
    OZNACENE.write_text(json.dumps(sez, ensure_ascii=False), encoding="utf-8")
    return len(sez)


def zapomen_oznacene():
    """Volá se až po úspěšném odeslání – při chybě (síť, moc velký soubor) označení nesmí zmizet."""
    try:
        OZNACENE.unlink(missing_ok=True)
    except OSError:
        pass


def _oznacene():
    try:
        if time.time() - OZNACENE.stat().st_mtime > OZNACENE_DNU * 86400:
            return []
        return [str(x) for x in json.loads(OZNACENE.read_text(encoding="utf-8"))]
    except Exception:
        return []


def uloz_beh(vysledky, log, slozka):
    """Poslední zpracování na disk: hlášení se často posílá až po restartu (aktualizaci), kdy ho paměť už nemá."""
    try:
        POSLEDNI_BEH.parent.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(POSLEDNI_BEH, json.dumps(
            {"slozka": str(slozka) if slozka else None, "log": list(log or [])[-500:],
             "vysledky": [{k: v for k, v in r.items() if k != "nahled"} for r in (vysledky or [])]},
            ensure_ascii=False, default=str))
    except Exception as e:  # noqa: BLE001
        zapis_vyjimku("uložení posledního zpracování", e)


def _beh_ze_zaznamu():
    """Poslední složka podle záznamů Kontroly (zpracování ze starší verze, která ho na disk neukládala)."""
    def cas(p):
        try:
            return p.stat().st_mtime
        except OSError:
            return 0
    zaznamy = []
    for p in sorted(N.ZAZNAMY.glob("*.json"), key=cas, reverse=True)[:400]:
        try:
            z = json.loads(p.read_text(encoding="utf-8"))
            if z.get("cesta") and "subjekty" in z:
                zaznamy.append((float(z.get("cas") or 0), p.stem, z))
        except Exception:  # noqa: BLE001
            continue
    if not zaznamy:
        return [], [], None
    zaznamy.sort(key=lambda x: x[0], reverse=True)
    slozka = Path(zaznamy[0][2]["cesta"]).parent
    return [{"id": i, "soubor": z.get("soubor"), "cesta": z["cesta"], "akce": z.get("akce"), "kontrola": z.get("kontrola") or [],
             "osob": len(z["subjekty"]), "publikum": bool(z.get("publikum"))}
            for _c, i, z in zaznamy if Path(z["cesta"]).parent == slozka], [], slozka


def posledni_beh(vysledky=None, log=None, slozka=None):
    """Zpracování, kterého se hlášení týká: z paměti, po restartu z disku, jinak podle záznamů Kontroly."""
    novych = lambda vys: any(not v.get("preskoceno") for v in vys or [])      # samé přeskočené = o fotkách nic neříkají
    if novych(vysledky):
        return vysledky, log, slozka
    try:
        d = json.loads(POSLEDNI_BEH.read_text(encoding="utf-8"))
        vys, lg, sl = [dict(v) for v in d["vysledky"]], d.get("log") or [], d.get("slozka")
        if not novych(vys):
            raise ValueError
        try:                                 # co fotograf mezitím v Kontrole opravil
            from . import kontrola as K
            for v, nove in K.zmeny_vysledku([v for v in vys if v.get("id")]):
                v.update(nove)
        except Exception as e:  # noqa: BLE001
            zapis_vyjimku("diagnostika – stav Kontroly", e)
    except Exception:  # noqa: BLE001 – soubor není nebo je poškozený
        try:
            vys, lg, sl = _beh_ze_zaznamu()
        except Exception as e:  # noqa: BLE001
            zapis_vyjimku("diagnostika – záznamy", e)
            vys, lg, sl = [], [], None
    return vys, (log or lg), (slozka or sl)


def _problemove(vysledky, slozka, nenalezene=None):
    """Fotky k přiložení: označené v Kontrole, s chybou, ke kontrole, bez nalezené tváře – nejvýš MAX_FOTEK.
    Fotky, které na svém místě už nejsou (přesunuté, odpojený disk), se vypíšou do nenalezene."""
    out, videno = [], set()
    def pridej(p, duvod):
        if not p or str(p) in videno or len(out) >= MAX_FOTEK:
            return
        videno.add(str(p))
        if p.exists():
            out.append((p, duvod))
        elif nenalezene is not None and len(nenalezene) < 50:
            nenalezene.append({"cesta": str(p), "duvod": duvod})
    for c in _oznacene():
        pridej(Path(c), "označeno v Kontrole")
    cesta = lambda v: Path(v["cesta"]) if v.get("cesta") else (Path(slozka) / v["soubor"] if slozka and v.get("soubor") else None)
    for v in vysledky or []:
        if v.get("chyba"):
            pridej(cesta(v), "chyba")
    for v in vysledky or []:
        if v.get("kontrola"):
            pridej(cesta(v), "ke kontrole: " + " | ".join(map(str, v["kontrola"]))[:300])
    for v in vysledky or []:
        if v.get("osob") == 0 and not v.get("publikum"):
            pridej(cesta(v), "bez nalezené tváře")
    return out


def _zaznamy(vysledky):
    """Záznamy rozpoznání posledního běhu (rámečky, zdroje, přečtené texty z dresů) – bez otisků tváří."""
    out = {}
    for v in vysledky or []:
        zp = N.ZAZNAMY / f"{v.get('id', '')}.json"
        if not v.get("id") or not zp.exists():
            continue
        try:
            d = json.loads(zp.read_text(encoding="utf-8"))
            for s_ in d.get("subjekty", []):
                s_.pop("e", None)
            out[v.get("soubor", v["id"])] = d
        except Exception:
            pass
    # záznamy fotek označených v Kontrole (nemusí být z posledního běhu)
    cesty = set(_oznacene())
    if cesty and N.ZAZNAMY.exists():
        for zp in N.ZAZNAMY.glob("*.json"):
            try:
                d = json.loads(zp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if d.get("cesta") in cesty:
                for s_ in d.get("subjekty", []):
                    s_.pop("e", None)
                out[d.get("soubor", zp.stem)] = d
    return out


def export(vysledky=None, log=None, slozka=None, s_fotkami=True, cil_slozka=None):
    """Vytvoří Popisky-diagnostika-<čas>.zip a vrátí jeho cestu."""
    import cv2
    vysledky, log, slozka = posledni_beh(vysledky, log, slozka)
    cil_slozka = Path(cil_slozka or (N.KOREN / "export"))
    cil_slozka.mkdir(parents=True, exist_ok=True)
    cil = cil_slozka / f"Popisky-diagnostika-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    js = lambda o: json.dumps(o, ensure_ascii=False, indent=1, default=str)
    with zipfile.ZipFile(cil, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("CTI_ME.txt", "Diagnostika programu Popisky pro vývojáře. Neobsahuje přístupové klíče ani tokeny.\n"
                                 "system.json – Mac a verze; deník.log – chyby s celým výpisem; posledni_beh.json – poslední zpracování;\n"
                                 "nastaveni.json, popisky/, soupisky/, databaze.json, zaznamy.json; fotky/ – problémové fotky (zmenšené) a rozbor.\n")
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
        z.writestr("posledni_beh.json", TOKENY.sub("***", js({"slozka": str(slozka) if slozka else None, "log": log or [],
                                             "vysledky": [{k: v for k, v in r.items() if k != "nahled"} for r in (vysledky or [])]})))
        try:
            from . import synchronizace as SY
            nas = SY.nastaveni()
            z.writestr("sdileni.json", js({"repo": nas.get("repo"), "jmeno": nas.get("jmeno"),
                                            "stav": {k: v for k, v in SY.nacti_stav().items()
                                                     if k in ("posledni", "chyba", "posledni_pokus", "info_format")}}))
        except Exception as e:  # noqa: BLE001
            z.writestr("sdileni.json", js({"chyba": str(e)}))
        zaz = _zaznamy(vysledky)
        if zaz:
            z.writestr("zaznamy.json", js(zaz))
            try:                             # odkud program lidi zná (počet fotek a naučených tváří)
                from .databaze import Databaze, nacti_naucene
                db, nau = Databaze(), nacti_naucene()
                klice = {s_.get(k) for d in zaz.values() for s_ in d.get("subjekty", []) for k in ("osoba", "navrh") if s_.get(k)}
                z.writestr("zname_osoby.json", js({k: {"jmeno": db.osoby[k].jmeno if k in db.osoby else k,
                                                       "fotek": len(db.osoby[k].reference) if k in db.osoby else 0,
                                                       "nauceno": len(nau.get(k, {}).get("plus", [])),
                                                       "omylu": len(nau.get(k, {}).get("minus", []))} for k in klice}))
            except Exception as e:  # noqa: BLE001
                zapis_vyjimku("diagnostika – známé osoby", e)
        if s_fotkami:
            from .tvare import TvarovyModel
            from . import dresy
            try:
                model = TvarovyModel()
            except Exception as e:  # noqa: BLE001
                model = None
                zapis_vyjimku("diagnostika – model", e)
            rozbor, nenalezene, pouzite = {}, [], set()
            for p, duvod in _problemove(vysledky, slozka, nenalezene):
                nazev, i = p.stem, 2                 # stejně pojmenované fotky z různých složek se nesmí přepsat
                while nazev.lower() in pouzite:
                    nazev, i = f"{p.stem}_{i}", i + 1
                pouzite.add(nazev.lower())
                klic = nazev + p.suffix
                try:
                    img = cv2.imread(str(p), cv2.IMREAD_REDUCED_COLOR_2)     # stejně jako při zpracování
                    if img is None:
                        rozbor[klic] = {"duvod": duvod, "chyba": "nejde načíst"}
                        continue
                    r = {"duvod": duvod}
                    if model:
                        r["tvare"] = model.diagnostika(img)
                    dresy.reset_stavu() if dresy.STAV["vypnuto"] else None
                    if dresy.DOSTUPNE:
                        r["postavy"] = []
                        for b in dresy.najdi_postavy(img)[:10]:
                            x, y, w, h = b
                            H, W = img.shape[:2]
                            vyrez = img[max(0, int(y)):min(H, int(y + h * 0.8)), max(0, int(x - w * 0.05)):min(W, int(x + w * 1.05))]
                            ocr = dresy.precti_dres(vyrez) if vyrez.size else {}
                            r["postavy"].append({"box": [round(float(v)) for v in b], "texty": ocr.get("texty", []),
                                                 "cisla": ocr.get("cisla", [])})
                    else:
                        r["postavy"] = "Vision nedostupné"
                    r["vision_stav"] = dict(dresy.STAV)
                    rozbor[klic] = r
                    h, w = img.shape[:2]
                    s = min(1.0, 2400 / max(h, w))
                    male = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
                    ok, buf = cv2.imencode(".jpg", male, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    if ok:
                        z.writestr(f"fotky/{nazev}.jpg", buf.tobytes())
                except Exception as e:  # noqa: BLE001
                    rozbor[klic] = {"duvod": duvod, "chyba": f"{type(e).__name__}: {e}",
                                      "vypis": traceback.format_exc()}
            z.writestr("fotky/rozbor.json", js(rozbor))
            if nenalezene:
                z.writestr("fotky/nenalezene.json", js(nenalezene))
    zapis(f"Vytvořena diagnostika {cil.name}, fotek: {pocet_fotek(cil)}")
    return cil


def pocet_fotek(zip_cesta):
    """Kolik fotek je v souboru opravdu uložených."""
    try:
        with zipfile.ZipFile(zip_cesta) as z:
            return sum(1 for n in z.namelist() if n.startswith("fotky/") and n.endswith(".jpg"))
    except Exception:  # noqa: BLE001
        return 0
