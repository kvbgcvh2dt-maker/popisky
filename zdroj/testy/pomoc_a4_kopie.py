"""Pomocné funkce pro zz_a4_* (audit: stejná fotka podruhé). Nic netestuje samo."""
import shutil
import cv2
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K
from popisky.zpracovani import Popisovac

KONTROLA = "KONTROLA"


def beh(a, soubory, znovu=False, nanecisto=False, na_miste=True):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=na_miste)
    try:
        return [p.zpracuj(f, znovu=znovu, nanecisto=nanecisto) for f in soubory]
    finally:
        p.zavri()


def priprav(na_miste=True, nanecisto_nejdriv=False, slozka="zapas", jmeno="IMG_1.jpg"):
    """Popíše hokej_lavicka.jpg, v Kontrole určí 4 hráče (3 noví, 1 nejdřív omylem Obama → „Není to X“ → nový),
    2 tváře ignoruje, přidá ruční rámeček s novým člověkem, přidá klíčové slovo „Ručně“ a odebere „Sport“.
    Vrátí (akce, cesta originálu, id záznamu, ocekavane meta)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Zápas", popisek="Hokej. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"],
             klicova_slova=["Hokej", "Sport"])
    d = N.VSTUP / slozka
    d.mkdir(parents=True, exist_ok=True)
    orig = d / jmeno
    shutil.copy(DATA / "hokej_lavicka.jpg", orig)
    if nanecisto_nejdriv:
        v = beh(a, [orig], nanecisto=True, na_miste=na_miste)[0]
    else:
        v = beh(a, [orig], na_miste=na_miste)[0]
    zid = v["id"]
    hraci = {0: "Adam Prvni", 1: "Bedrich Druhy", 2: "Cyril Treti"}
    K.uloz(zid, [{"i": i, "co": "nova", "jmeno": j, "data": {"skupina": "Hokej"}} for i, j in hraci.items()])
    K.uloz(zid, [{"i": 3, "co": "ignorovat"}, {"i": 4, "co": "ignorovat"}])
    K.uloz(zid, [{"i": 5, "co": "osoba", "jmeno": "Barack Obama"}])       # omyl
    K.uloz(zid, [{"i": 5, "co": "odebrat"}])                               # „Není to X“
    K.uloz(zid, [{"i": 5, "co": "nova", "jmeno": "David Ctvrty", "data": {"skupina": "Hokej"}}])
    K.uloz(zid, [{"i": -1, "novy": {"x": 0.25, "y": 0.62, "w": 0.06, "h": 0.12}, "co": "nova", "jmeno": "Emil Paty",
                  "data": {"skupina": "Hokej"}}])                           # člověk zády – ruční rámeček
    det = K.detail(zid)
    K.uloz_slova(zid, [s for s in det["slova"] if s != "Sport"] + ["Ručně"])
    z = K.nacti(zid)
    assert not K.ke_kontrole(z)
    if nanecisto_nejdriv:
        beh(a, [orig], na_miste=na_miste)                                  # Popsat fotky
    hotova = orig if na_miste else N.HOTOVO / a.nazev / jmeno
    m = meta(hotova)
    assert KONTROLA not in m["klicova_slova"]
    assert "Ručně" in m["klicova_slova"] and "Sport" not in m["klicova_slova"]
    assert len(m["osoby"]) == 5 and "Barack Obama" not in m["osoby"]
    return a, orig, zid, m


def stav(soubor):
    m = meta(soubor)
    return {"osoby": m["osoby"], "popisek": m["popisek"], "kontrola": KONTROLA in m["klicova_slova"],
            "slova": sorted(x for x in m["klicova_slova"] if x != KONTROLA)}


def ocek(m):
    return {"osoby": m["osoby"], "popisek": m["popisek"], "kontrola": False,
            "slova": sorted(x for x in m["klicova_slova"] if x != KONTROLA)}


def zaznam_ok(zid):
    """Ruční rozhodnutí v záznamu zůstala."""
    z = K.nacti(zid)
    ign = sum(1 for s in z["subjekty"] if s.get("ignorovat"))
    rucni_ramecek = any(s.get("pridano") for s in z["subjekty"])
    return {"ignorovano": ign, "rucni_ramecek": rucni_ramecek, "slova_rucne": z.get("slova_rucne"),
            "slova_bez": z.get("slova_bez"), "kontrola": K.ke_kontrole(z), "cesta": z.get("cesta")}
