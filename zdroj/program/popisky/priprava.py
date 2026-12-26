"""Příprava před zápasem (2.9.1, volitelná): kteří hráči ze soupisek akce mají málo dobrých fotek tváře."""
from collections import Counter

from . import nastaveni as N

DOST = 4                      # od čtvrté tváře program průměruje víc shod a hráče pozná spolehlivěji


def prehled(akce_nazev, dost=DOST):
    from . import samouceni
    from .databaze import Databaze, nacti_naucene
    p = N.AKCE / f"{akce_nazev}.txt"
    if not akce_nazev or p.parent != N.AKCE or not p.is_file():
        return {"tymy": [], "chybi_soupiska": []}
    a, db = N.nacti_akci(p), Databaze()
    nau = nacti_naucene()
    samo = Counter(x["k"] for x in samouceni.nacti()) if samouceni.zapnuto() else {}
    tymy, chybi = [], []
    for nazev, _b in a.tymy:
        klub = db.najdi_klub(nazev)
        if not klub:
            chybi.append(nazev)
            continue
        hraci = []
        for cislo, jmeno, post in db.soupisky[klub]:
            k = N.normalizuj(jmeno)
            o = db.osoby.get(k)
            fotek = len(o.reference) if o else 0
            nauceno = len((nau.get(k) or {}).get("plus", [])) + samo.get(k, 0)
            if fotek + nauceno < dost:
                hraci.append({"jmeno": o.jmeno if o else jmeno, "cislo": cislo, "post": post, "fotek": fotek, "nauceno": nauceno})
        hraci.sort(key=lambda h: (h["fotek"] + h["nauceno"], int(h["cislo"] or 0)))
        tymy.append({"klub": klub, "celkem": len(db.soupisky[klub]), "malo": hraci})
    return {"tymy": tymy, "chybi_soupiska": chybi}
