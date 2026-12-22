"""Rozbor pro stránku Statistiky (2.7.0): lidé a akce z místních záznamů Kontroly.

Počítá se jen z toho, co je v tomto počítači (záznamy popsaných fotek, místní databáze tváří,
místní počitadla omylů) – nic z toho se nikam neposílá.
"""
import datetime as dt
import time

from . import nastaveni as N

SLABA_GALERIE = 2          # osoba s nejvýš tolika fotkami tváře se pozná hůř – stojí za to doplnit


def _zacatek(obdobi):
    d = dt.date.today()
    if obdobi == "tyden":
        d = d - dt.timedelta(days=d.weekday())
    elif obdobi == "mesic":
        d = d.replace(day=1)
    else:
        return 0.0
    return time.mktime(d.timetuple())


def _jmeno(db, k):
    o = db.osoby.get(k)
    return o.jmeno if o else str(k)


def rozbor():
    """{"tyden"|"mesic"|"celkem": {"lide": [...], "akce": [...]}, "plete": [...], "slabe": [...], "slabych": n}"""
    from . import kontrola as K
    from . import statistiky as ST
    from .databaze import Databaze, nacti_naucene
    db = Databaze()
    zaznamy = []
    for _p, z in list(K._zaznamy_s_cache()):
        if not isinstance(z, dict) or "subjekty" not in z or z.get("ceka") in ("odebrat", "presunout"):
            continue
        zaznamy.append(z)
    vys = {}
    vyskyt = {}                                   # osoba -> na kolika fotkách celkem (pro „slabá galerie“)
    for obd in ("tyden", "mesic", "celkem"):
        od = _zacatek(obd)
        lide, akce = {}, {}
        for z in zaznamy:
            try:
                cas = float(z.get("cas") or 0)
            except (TypeError, ValueError):
                cas = 0.0
            if cas < od:
                continue
            hl = [s for s in z["subjekty"] if s.get("hlavni") and not s.get("ignorovat")]
            osoby = {s["osoba"] for s in hl if s.get("osoba")}
            rucne = any(s.get("rucne") for s in z["subjekty"])
            kon = K.ke_kontrole(z)
            for k in osoby:
                x = lide.setdefault(k, {"fotek": 0, "rucne": 0, "posledni": 0.0})
                x["fotek"] += 1
                x["rucne"] += int(any(s.get("rucne") and s.get("osoba") == k for s in hl))
                x["posledni"] = max(x["posledni"], cas)
                if obd == "celkem":
                    vyskyt[k] = vyskyt.get(k, 0) + 1
            a = akce.setdefault(z.get("akce") or "", {"fotek": 0, "kontrola": 0, "samo": 0, "publikum": 0,
                                                       "osoby": set(), "posledni": 0.0})
            a["fotek"] += 1
            a["kontrola"] += int(kon)
            a["samo"] += int(not kon and not rucne)
            a["publikum"] += int(bool(z.get("publikum")))
            a["osoby"] |= osoby
            a["posledni"] = max(a["posledni"], cas)
        vys[obd] = {
            "lide": [{"jmeno": _jmeno(db, k), "fotek": v["fotek"], "rucne": v["rucne"], "posledni": v["posledni"]}
                     for k, v in sorted(lide.items(), key=lambda kv: (-kv[1]["fotek"], _jmeno(db, kv[0]).casefold()))[:12]],
            "lidi_celkem": len(lide),
            "akce": [{"akce": k, "fotek": v["fotek"], "kontrola": v["kontrola"], "samo": v["samo"], "publikum": v["publikum"],
                      "osob": len(v["osoby"]), "posledni": v["posledni"]}
                     for k, v in sorted(akce.items(), key=lambda kv: -kv[1]["posledni"])[:15]],
        }
    # koho program plete (místní počitadlo omylů z Kontroly)
    om = ST.nacti().get("omyly_osob") or {}
    vys["plete"] = [{"jmeno": _jmeno(db, k), "omylu": int(v.get("n", 0)), "posledni": str(v.get("posledni", ""))[:10]}
                    for k, v in sorted(om.items(), key=lambda kv: -int((kv[1] or {}).get("n", 0)))
                    if isinstance(v, dict) and int(v.get("n", 0)) > 0][:10]
    # komu chybí fotky tváře: málo fotek i naučených tváří; nejdřív ti, kdo jsou na fotkách nejčastěji
    try:
        nau = nacti_naucene()
    except Exception:
        nau = {}
    slabe = []
    for k, o in db.osoby.items():
        fotek = len(o.reference)
        naucenych = len((nau.get(k) or {}).get("plus") or [])
        if fotek + naucenych <= SLABA_GALERIE:
            slabe.append({"jmeno": o.jmeno, "skupina": o.skupina or "", "fotek": fotek, "naucenych": naucenych,
                          "na_fotkach": vyskyt.get(k, 0)})
    slabe.sort(key=lambda x: (-x["na_fotkach"], x["fotek"] + x["naucenych"], x["jmeno"].casefold()))
    vys["slabych"] = len(slabe)
    vys["slabe"] = slabe[:15]
    vys["sekund_na_jmeno"] = SEKUND_NA_JMENO
    return vys


SEKUND_NA_JMENO = 20       # odhad: tolik času ušetří každé jméno, které program doplní sám (dohledat + napsat)
