"""Statistiky využití programu (jen počty – žádné fotky, popisky ani jména).

Každá aplikace si počítá, kolik fotek načetla a popsala, kolik tváří poznala, kolik rozhodnutí
proběhlo v Kontrole, kolik dat přenesla přes GitHub atd. – po týdnech a měsících.
Při synchronizaci (nejvýš jednou za pár hodin) nahraje souhrn do sdíleného repozitáře
(statistiky/<jméno>.json). Správci pak v aplikaci vidí přehled za celý tým.
"""
import datetime as dt
import json
import platform
import threading
import time

from . import nastaveni as N

SOUBOR = N.KOREN / ".aktualizace" / "statistiky.json"
INTERVAL_NAHRANI = 3 * 3600
POCITADLA = ("spusteni", "fotek_nacteno", "fotek_popsano", "tvari_poznano", "ke_kontrole", "rozhodnuti",
             "nauceno", "synchronizaci", "nahrano_b", "stazeno_b", "oprav", "navrhu",
             # 2.7.0 – úspěšnost: nejisté / neznámé tváře při popisování, tváře určené v Kontrole ručně,
             # omyly (program napsal jméno, fotograf ho v Kontrole opravil nebo odebral)
             "tvari_nejiste", "tvari_rucne", "omylu")
_ZAMEK = threading.Lock()
_CEKA = {}                 # dávkování zápisu (počítadla z přenosu dat přibývají po stovkách)
_POSLEDNI_ZAPIS = [0.0]


def _tyden(d=None):
    d = d or dt.date.today()
    r, t, _ = d.isocalendar()
    return f"{r}-W{t:02d}"


def _mesic(d=None):
    d = d or dt.date.today()
    return f"{d.year}-{d.month:02d}"


def _posledni_mesice(n):
    d = dt.date.today()
    out = []
    for i in range(n - 1, -1, -1):
        r, m = divmod(d.year * 12 + d.month - 1 - i, 12)
        out.append(f"{r}-{m + 1:02d}")
    return out


def nacti():
    try:
        d = json.loads(SOUBOR.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {"tydny": {}, "mesice": {}, "celkem": {}}


def _uloz(d):
    SOUBOR.parent.mkdir(parents=True, exist_ok=True)
    tmp = SOUBOR.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    tmp.replace(SOUBOR)


def _zapis_cekajici():
    if not _CEKA:
        return
    d = nacti()
    t, m = _tyden(), _mesic()
    for k, v in _CEKA.items():
        for sekce, klic in (("tydny", t), ("mesice", m)):
            z = d.setdefault(sekce, {}).setdefault(klic, {})
            z[k] = z.get(k, 0) + v
        d.setdefault("celkem", {})[k] = d["celkem"].get(k, 0) + v
    # starší než ~1 rok pryč
    d["tydny"] = dict(sorted(d.get("tydny", {}).items())[-60:])
    d["mesice"] = dict(sorted(d.get("mesice", {}).items())[-15:])
    d["posledni_aktivita"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    _CEKA.clear()
    try:
        _uloz(d)
    except OSError:
        pass
    _POSLEDNI_ZAPIS[0] = time.time()


def pricti(**kw):
    """pricti(fotek_popsano=1, tvari_poznano=3) – bezpečné z libovolného vlákna, nikdy nevyhodí chybu."""
    try:
        with _ZAMEK:
            for k, v in kw.items():
                if k in POCITADLA and v:
                    _CEKA[k] = _CEKA.get(k, 0) + int(v)
            # přenos dat se zapisuje dávkově, ostatní hned
            if set(kw) - {"nahrano_b", "stazeno_b"} or time.time() - _POSLEDNI_ZAPIS[0] > 30:
                _zapis_cekajici()
    except Exception:
        pass


def zapis_omyl(klic):
    """Program u osoby napsal špatné jméno (jen místně – pro „koho program plete“ ve Statistikách)."""
    try:
        with _ZAMEK:
            d = nacti()
            o = d.setdefault("omyly_osob", {})
            z = o.get(klic) if isinstance(o.get(klic), dict) else {"n": 0}
            z["n"] = int(z.get("n", 0)) + 1
            z["posledni"] = time.strftime("%Y-%m-%d")
            o[klic] = z
            if len(o) > 500:                       # nejstarší pryč
                for k in sorted(o, key=lambda k: o[k].get("posledni", ""))[:len(o) - 500]:
                    o.pop(k, None)
            _uloz(d)
    except Exception:
        pass


def uloz_ted():
    try:
        with _ZAMEK:
            _zapis_cekajici()
    except Exception:
        pass


def souhrn_pro_sdileni(jmeno):
    """Malý JSON, který se nahraje do repozitáře (posledních 26 týdnů a 13 měsíců)."""
    uloz_ted()
    d = nacti()
    try:
        verze = (N.PROGRAM / "verze.txt").read_text().strip()
    except OSError:
        verze = ""
    try:
        from .databaze import Databaze
        db = Databaze()
        databaze = {"osob": len(db.osoby), "fotek": sum(len(o.reference) for o in db.osoby.values())}
    except Exception:
        databaze = {}
    return {
        "jmeno": jmeno, "verze": verze, "jazyk": str(N.nacti_nastaveni().get("JAZYK", "cs")),
        "system": f"macOS {platform.mac_ver()[0]}" if platform.system() == "Darwin" else platform.system(),
        "posledni_aktivita": d.get("posledni_aktivita", ""), "nahrano": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tydny": dict(sorted(d.get("tydny", {}).items())[-26:]),
        "mesice": dict(sorted(d.get("mesice", {}).items())[-13:]),
        "celkem": d.get("celkem", {}), "databaze": databaze,
    }


def _verze():
    try:
        return (N.PROGRAM / "verze.txt").read_text().strip()
    except OSError:
        return ""


def je_cas_nahrat(vynutit=False):
    d = nacti()
    # po aktualizaci hned (aby správci viděli správnou verzi), jinak nejvýš jednou za pár hodin
    return vynutit or d.get("nahrano_verze") != _verze() or time.time() - float(d.get("nahrano_ts", 0)) >= INTERVAL_NAHRANI


def nahrano():
    with _ZAMEK:
        d = nacti()
        d["nahrano_ts"] = time.time()
        d["nahrano_verze"] = _verze()
        try:
            _uloz(d)
        except OSError:
            pass


# ------------------------------------------------------------------ přehled pro správce
def _cislo(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _slovnik(x):
    return x if isinstance(x, dict) else {}


def _cisty_blok(b):
    return {k: _cislo(v) for k, v in (b or {}).items() if k in POCITADLA} if isinstance(b, dict) else {}


def prehled_z_repa(soubory_repa, nacti_json):
    """soubory_repa: {cesta: položka stromu (s 'size')}, nacti_json(položka) -> dict.
    Vrací přehled pro stránku Statistiky."""
    uzivatele = []
    for cesta, e in sorted(soubory_repa.items()):
        if not (cesta.startswith("statistiky/") and cesta.endswith(".json") and cesta.count("/") == 1):
            continue
        try:
            d = nacti_json(e)
        except Exception:
            continue
        tydny = {str(k)[:10]: _cisty_blok(v) for k, v in list(_slovnik(d.get("tydny")).items())[:60]}
        mesice = {str(k)[:7]: _cisty_blok(v) for k, v in list(_slovnik(d.get("mesice")).items())[:15]}
        uzivatele.append({
            "jmeno": str(d.get("jmeno", cesta[11:-5]))[:60], "verze": str(d.get("verze", ""))[:20],
            "jazyk": str(d.get("jazyk", ""))[:5], "system": str(d.get("system", ""))[:40],
            "posledni_aktivita": str(d.get("posledni_aktivita", ""))[:19], "nahrano": str(d.get("nahrano", ""))[:19],
            "tydny": tydny, "mesice": mesice, "celkem": _cisty_blok(d.get("celkem")),
            "databaze": {k: _cislo(v) for k, v in _slovnik(d.get("databaze")).items() if k in ("osob", "fotek")},
        })
    clenove, velikost_db = [], 0
    for cesta, e in soubory_repa.items():
        cc = cesta.split("/")
        if len(cc) == 3 and cc[0] == "clenove":
            velikost_db += _cislo(_slovnik(e).get("size"))
            if cc[2] == "info.json":
                try:
                    d = nacti_json(e)
                    clenove.append({"jmeno": cc[1][:60], "datum": str(d.get("datum", ""))[:16],
                                    "verze": str(d.get("verze_programu", ""))[:20],
                                    "osob": _cislo(_slovnik(d.get("pocty")).get("osob")),
                                    "fotek": _cislo(_slovnik(d.get("pocty")).get("fotek")),
                                    "velikost": sum(_cislo(c.get("velikost")) for c in (d.get("casti") if isinstance(d.get("casti"), list) else [])
                                                    if isinstance(c, dict))})
                except Exception:
                    pass
    opravy_tydny = {}
    for cesta in soubory_repa:
        if cesta.startswith("opravy/") and cesta.endswith(".json"):
            kdy = cesta[7:15]
            try:
                t = _tyden(dt.date(int(kdy[:4]), int(kdy[4:6]), int(kdy[6:8])))
            except ValueError:
                continue
            opravy_tydny[t] = opravy_tydny.get(t, 0) + 1
    return {
        "uzivatele": uzivatele, "clenove": sorted(clenove, key=lambda c: c["jmeno"].lower()),
        "velikost_repa": sum(_cislo(_slovnik(e).get("size")) for e in soubory_repa.values()), "velikost_db": velikost_db,
        "opravy_celkem": sum(opravy_tydny.values()), "opravy_tydny": dict(sorted(opravy_tydny.items())[-26:]),
        "navrhu": sum(1 for c in soubory_repa if c.startswith("navrhy/")),
        "zadosti": sum(1 for c in soubory_repa if c.startswith("zadosti/")),
        "tyden": _tyden(), "mesic": _mesic(),
        "tydny": [_tyden(dt.date.today() - dt.timedelta(weeks=i)) for i in range(11, -1, -1)],
        "mesice": _posledni_mesice(6),
    }
