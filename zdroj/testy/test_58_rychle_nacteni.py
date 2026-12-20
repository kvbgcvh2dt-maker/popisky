"""2.2.0: rychlé opakované načtení (už popsané fotky se ani neotevírají) a čtení další fotky na pozadí."""
import os, cv2
from conftest import N, DATA, osoba, akce, meta
from popisky.zpracovani import Popisovac, s_predcitanim


def _fotky(n=3):
    img = cv2.imread(str(DATA / "two_people.jpg"))
    for k in range(n):
        cv2.imwrite(str(N.VSTUP / f"f{k}.jpg"), cv2.convertScaleAbs(img, alpha=1.0, beta=8 * k))
    return sorted(N.VSTUP.glob("*.jpg"))


def _beh(a, nanecisto, znovu=False, sledovat=None):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    if sledovat is not None:
        puv = p.nacti_obraz
        p.nacti_obraz = lambda f: (sledovat.append(f.name), puv(f))[1]
    try:
        return [p.zpracuj(f, znovu=znovu, nanecisto=nanecisto, img=img)
                for f, img in s_predcitanim(sorted(N.VSTUP.glob("*.jpg")), p, znovu)]
    finally:
        p.zavri()


def test_popsane_fotky_se_neotviraji():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky()
    cteno = []
    v = _beh(a, nanecisto=False, sledovat=cteno)                    # Popsat: každá fotka přečtená právě jednou
    assert sorted(cteno) == [f.name for f in soubory]
    assert all(x["jmena"] == ["Barack Obama", "Joe Biden"] for x in v)
    cteno.clear()
    assert all(r is None for r in _beh(a, nanecisto=True, sledovat=cteno))   # znovu Načíst: nic se neotevře
    assert cteno == []
    # fotograf změnil jednu fotku (popisek v Photo Mechanicu) → ta se přečte, ale pořád se přeskočí jako popsaná
    st = soubory[1].stat(); os.utime(soubory[1], ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert all(r is None for r in _beh(a, nanecisto=True, sledovat=cteno))
    assert cteno == ["f1.jpg"]
    cteno.clear()
    # vědomě znovu → přečte a rozpozná všechny
    v2 = _beh(a, nanecisto=True, znovu=True, sledovat=cteno)
    assert sorted(cteno) == [f.name for f in soubory] and all(x["jmena"] == ["Barack Obama", "Joe Biden"] for x in v2)


def test_nova_fotka_se_stejnym_jmenem_se_rozpozna():
    """Jiná fotka uložená pod stejným názvem (nový export) se nesmí přeskočit podle staré paměti."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    f = N.VSTUP / "f0.jpg"
    cv2.imwrite(str(f), cv2.imread(str(DATA / "biden.jpg")))
    _beh(a, nanecisto=False)
    cv2.imwrite(str(f), cv2.imread(str(DATA / "obama.jpg")))
    v = _beh(a, nanecisto=False)
    assert v[0] and v[0]["jmena"] == ["Barack Obama"]
    assert meta(f)["osoby"] == ["Barack Obama"]


def test_predcitani_dava_stejny_vysledek_a_jde_prerusit():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    soubory = _fotky(4)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        for f, img in s_predcitanim(soubory, p):
            assert img is not None and (img == p.nacti_obraz(f)).all()
            break                                                   # přerušení (Zastavit) nic nezasekne
    finally:
        p.zavri()
