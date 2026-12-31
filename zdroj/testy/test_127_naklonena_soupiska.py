"""Soupiska ze zápisu: nakloněná, zešikma vyfocená nebo otočená fotka se nejdřív srovná."""
import re
import time

import numpy as np
import pytest
from conftest import DATA
from popisky import zapis as Z, zapis_srovnani as SR


def _matice(uhel=0.0, persp=0.0, osa="x", pomer=1.33):
    """Natočení (stupně) a sbíhání stran fotky na výšku; souřadnice 0–1 -> 0–1, nic se neořízne."""
    import cv2
    rohy = np.array([[0, 0], [1, 0], [1, pomer], [0, pomer]], float)
    q = rohy.copy()
    if persp and osa == "x":
        q[0] += [persp / 2, persp / 2]
        q[1] += [-persp / 2, persp / 2]
    elif persp:
        q[1] += [-persp / 2, persp / 2]
        q[2] += [-persp / 2, -persp / 2]
    a = np.deg2rad(uhel)
    q = q @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]).T
    q = (q - q.min(0)) / np.ptp(q, axis=0)
    return cv2.getPerspectiveTransform(np.float32([[0, 0], [1, 0], [1, 1], [0, 1]]), q.astype(np.float32)).astype(float)


def _naklon(slova, M):
    """Vodorovný rámeček kolem nakloněného slova – tak polohy vrací čtení textu."""
    out = []
    for s in slova:
        r = np.array([SR.bod(M, s[a], s[b]) for a, b in (("x0", "y0"), ("x1", "y0"), ("x1", "y1"), ("x0", "y1"))])
        out.append(dict(s, x0=r[:, 0].min(), x1=r[:, 0].max(), y0=r[:, 1].min(), y1=r[:, 1].max()))
    return out


def _lide(slova):
    return {(t["tym"], o["cislo"], o["jmeno"]) for t in Z.rozeber(slova)["tymy"] for o in t["lide"] if o["cislo"]}


@pytest.fixture(scope="module")
def rovna():
    return [s for s in Z.extrahuj_slova(DATA / "zapis_fotbal.pdf")[0] if s["p"] == 0]


def test_rovna_se_nemeni(rovna):
    volano = []
    s, foto = Z._cti_fotku(lambda: volano.append(1), lambda img: rovna)
    assert s is rovna and not volano                       # fotka se vůbec nenačítá


@pytest.mark.parametrize("uhel,persp,osa", [(4, 0, "x"), (-8, 0, "x"), (15, 0, "x"), (-25, 0, "x"), (0, .2, "x"), (0, .2, "y"), (10, .2, "x"), (-10, .15, "y")])
def test_naklonena(rovna, uhel, persp, osa):
    ocekavano = _lide(rovna)
    assert len(ocekavano) >= 25
    sikma = _naklon(rovna, _matice(uhel, persp, osa))
    t0 = time.perf_counter()
    s, _f = Z._cti_fotku(lambda: None, lambda img: sikma)
    assert time.perf_counter() - t0 < 1.5
    assert _lide(s) == ocekavano


def test_bez_srovnani_by_neprosla(rovna):
    assert len(_lide(_naklon(rovna, _matice(15))) & _lide(rovna)) < 15


def test_fotka_sedi_se_slovy():
    """Srovnaná fotka a srovnaná slova mají stejné souřadnice (z fotky se vyřezávají nepřečtené řádky)."""
    import cv2
    M0 = _matice(12, .1)
    img = np.full((1330, 1000, 3), 255, np.uint8)
    slova = []
    for i in range(12):
        for x in (0.1, 0.18, 0.4, 0.6, 0.85):
            y = 0.1 + i * 0.05
            slova.append(Z._slovo("slovo", x, y - 0.006, x + 0.05, y + 0.006, 0))
    for s in slova:
        u, v = SR.bod(M0, (s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2)
        cv2.circle(img, (round(u * 1000), round(v * 1330)), 4, (0, 0, 0), -1)
    sikma = _naklon(slova, M0)
    M = SR.matice(sikma)
    foto = SR.srovnej_fotku(img, M)
    H, W = foto.shape[:2]
    for s in SR.srovnej(sikma, M):
        x, y = round((s["x0"] + s["x1"]) / 2 * W), round((s["y0"] + s["y1"]) / 2 * H)
        assert foto[y - 3:y + 4, x - 3:x + 4].min() < 90


@pytest.mark.parametrize("otoc", [1, 2, 3])
def test_na_boku(rovna, otoc):
    """Zápis ležící na boku nebo vzhůru nohama: fotka se otočí a přečte znovu."""
    znacka = np.zeros((40, 30, 3), np.uint8)
    znacka[0, 0] = 255                                     # levý horní roh rovného listu
    poslana, cteni = np.rot90(znacka, otoc), []

    def cti(img):
        cteni.append(1)
        img = poslana if img is None else img
        return rovna if img.shape == (40, 30, 3) and img[0, 0, 0] else [dict(s, t="xx") for s in rovna]
    s, foto = Z._cti_fotku(lambda: poslana, cti)
    assert _lide(s) == _lide(rovna) and foto()[0, 0, 0] == 255 and len(cteni) <= 4


def test_neni_soupiska():
    """Málo textu: žádné další čtení ani chyba."""
    cteni = []
    s, _f = Z._cti_fotku(lambda: 1 / 0, lambda img: cteni.append(1) or [])
    assert s == [] and len(cteni) == 1


@pytest.mark.parametrize("bez", ["A", "B", "AB"])
def test_neprecteny_nadpis_tymu(bez):
    """Bez nadpisu „Domácí tým (A)“ hráči zmizeli, nebo spadli k druhému týmu."""
    def tabulka(y0, nadpis, cislo0):
        out = [Z._slovo(t, x, y0 - 0.006, x + 0.03, y0 + 0.006, 0) for x, t in nadpis]
        for i in range(12):
            y = y0 + 0.03 + 0.018 * i
            for x, t in ((0.05, str(cislo0 + i)), (0.08, "NOVÁK"), (0.13, "Jan"), (0.25, f"09{cislo0 + i}123456")):
                out.append(Z._slovo(t, x, y - 0.006, x + 0.006 * len(t), y + 0.006, 0))
        return out
    slova = []
    for y, t, c in ((0.1, "A", 10), (0.5, "B", 40)):
        slova += tabulka(y, [] if t in bez else [(0.05, "Domácí" if t == "A" else "Hostující"), (0.09, "tým"), (0.13, f"({t})")], c)
    tymy = Z.rozeber(slova)["tymy"]
    assert [(t["tym"], [o["cislo"] for o in t["lide"]]) for t in tymy] == [("A", [str(c) for c in range(10, 22)]), ("B", [str(c) for c in range(40, 52)])]


def test_slepena_slova():
    assert [x["t"] for x in Z._rozdel(Z._slovo("Domácítým(A)", 0, 0, 1, 1, 0))] == ["Domácí", "tým", "(A)"]
    assert [x["t"] for x in Z._rozdel(Z._slovo("91234567,2021", 0, 0, 1, 1, 0))] == ["91234567", "2021"]
    assert [x["t"] for x in Z._rozdel(Z._slovo("91234567,", 0, 0, 1, 1, 0))] == ["91234567"]
    for t in ("0912345678", "Novák", "12", "(LS)", "Domácí", "2021001A1A0206"):
        assert [x["t"] for x in Z._rozdel(Z._slovo(t, 0, 0, 1, 1, 0))] == [t]


def test_sestava_bez_osamocenych_cislic(rovna):
    """Sestava FAČR má za ID čárku a ročník; hráč bez přečteného čísla musí zůstat v tabulce."""
    s = [dict(w, t=w["t"] + ",") if re.fullmatch(r"\d{8}", w["t"]) else w for w in rovna]
    cele = sum(t["radku"] for t in Z.rozeber(rovna)["tymy"])
    h = Z._hraci(Z._radky(s), Z._kotvy(Z._radky(s)), s)
    pryc = {(x["s"]["x0"], x["s"]["y0"]) for x in h if len(x["cislo"]) == 1}
    assert len(pryc) >= 3
    assert sum(t["radku"] for t in Z.rozeber([w for w in s if (w["x0"], w["y0"]) not in pryc])["tymy"]) == cele


def test_roztec_kdyz_chybi_kazdy_druhy():
    """Rozteč řádků se nesmí zdvojnásobit, když se nepřečte každé druhé číslo (výřez řádku by zabral i sousedy)."""
    from popisky import zapis_kontrola as ZK
    hraci = [{"tym": "A", "p": 0, "y": 0.2 + 0.02 * i, "x": 0.05, "xj": 0.08, "reg": None} for i in (0, 1, 2, 4, 6, 8, 9, 11, 13, 15)]
    assert ZK._tabulky(hraci)[0]["roztec"] == pytest.approx(0.02)
