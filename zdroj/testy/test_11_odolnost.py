"""Odolnost rozpoznávání: zhoršené fotky nesmí nikdy vést ke ŠPATNÉMU jménu (raději nic + KONTROLA)."""
import cv2, numpy as np, pytest
from conftest import N, DATA, DL, osoba, akce
from popisky.zpracovani import Popisovac


def uprav(img, typ):
    h, w = img.shape[:2]
    if typ == "tma":        return cv2.convertScaleAbs(img, alpha=0.35, beta=-10)
    if typ == "presvetleno":return cv2.convertScaleAbs(img, alpha=1.6, beta=60)
    if typ == "rozmazani":  return cv2.GaussianBlur(img, (0, 0), 3)
    if typ == "pohyb":      k = np.zeros((15, 15), np.float32); k[7, :] = 1 / 15; return cv2.filter2D(img, -1, k)
    if typ == "sum":        return cv2.add(img, np.random.default_rng(0).normal(0, 18, img.shape).clip(0, 255).astype(np.uint8))
    if typ == "cernobila":  return cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    if typ == "maly":       return cv2.resize(img, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    if typ == "natoceni":   return cv2.warpAffine(img, cv2.getRotationMatrix2D((w / 2, h / 2), 18, 1), (w, h))
    if typ == "zrcadlo":    return cv2.flip(img, 1)
    if typ == "komprese":   return cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 15])[1], 1)
    if typ == "zakryti":
        o = img.copy(); cv2.rectangle(o, (0, int(h * 0.42)), (w, int(h * 0.62)), (30, 30, 30), -1); return o
    raise ValueError(typ)


TYPY = ["tma", "presvetleno", "rozmazani", "pohyb", "sum", "cernobila", "maly", "natoceni", "zrcadlo", "komprese", "zakryti"]


@pytest.fixture
def vysledky():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama_small.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    p = Popisovac(a, hlaseni=lambda *_: None)
    out = {}
    for zdroj, ocek in ((DATA / "obama2.jpg", {"Barack Obama"}), (DATA / "two_people.jpg", {"Barack Obama", "Joe Biden"})):
        img = cv2.imread(str(zdroj))
        for t in TYPY:
            f = N.VSTUP / f"{zdroj.stem}_{t}.jpg"
            cv2.imwrite(str(f), uprav(img, t))
            v = p.zpracuj(f, znovu=True)
            out[(zdroj.stem, t)] = (set(v["jmena"]), ocek, v["kontrola"])
    p.zavri()
    return out


def test_nikdy_spatne_jmeno(vysledky):
    spatne = {k: v for k, v in vysledky.items() if not v[0] <= v[1]}
    assert not spatne, spatne


def test_kdyz_nekoho_nepozna_je_fotka_ke_kontrole(vysledky):
    for k, (nasel, ocek, kontrola) in vysledky.items():
        if nasel != ocek:
            assert kontrola, k


def test_uspesnost(vysledky):
    ok = sum(1 for nasel, ocek, _ in vysledky.values() if nasel == ocek)
    print(f"\n   rozpoznáno správně a úplně: {ok}/{len(vysledky)}")
    for k, (nasel, ocek, kon) in sorted(vysledky.items()):
        if nasel != ocek:
            print("   nepoznáno:", k, "->", sorted(nasel) or "nikdo")
    assert ok >= len(vysledky) * 0.6


def test_cizi_lide_nikdy_nedostanou_jmeno():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama_small.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    p = Popisovac(a, hlaseni=lambda *_: None)
    for zdroj in (DL / "t1.jpg", DL / "lena.jpg", DL / "messi5.jpg"):
        img = cv2.imread(str(zdroj))
        for t in ("cernobila", "rozmazani", "tma", "zrcadlo"):
            f = N.VSTUP / f"cizi_{zdroj.stem}_{t}.jpg"
            cv2.imwrite(str(f), uprav(img, t))
            assert p.zpracuj(f, znovu=True)["jmena"] == [], (zdroj.name, t)
    p.zavri()
