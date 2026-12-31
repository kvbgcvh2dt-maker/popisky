"""Hráč určený v Kontrole ručně nesmí ve fotce zůstat ještě jednou jako „neznámý“: rámeček celé postavy,
kterou program poznal podle čísla dresu, patří témuž člověku (oranžové čáry přes celou fotku)."""
import shutil
from conftest import N, DATA, osoba, akce
from popisky import dresy, kontrola as K
from popisky.zpracovani import Popisovac


def _fotka(monkeypatch, znamy=False, posun=0.0):
    """Hráč 21 s tváří; soused v zákrytu má střed postavy blíž, tvář se proto přiřadí k jeho postavě."""
    osoba("Jan Fotbalista", "Fotbal", DATA / ("obama.jpg" if znamy else "biden.jpg"))
    (N.SOUPISKY / "FC Domaci.csv").write_text("21;Jan Fotbalista\n", encoding="utf-8")
    from popisky.tvare import TvarovyModel
    boxy = {}

    def postavy(img, m=1600):
        x, y, w, h = TvarovyModel().najdi(img)[0]["box"]
        cx, H = x + w / 2, img.shape[0]
        boxy["jeho"] = (cx - 1.7 * w + posun * w, y - 0.3 * h, 2.4 * w, H - y + 0.3 * h)
        return [boxy["jeho"], (cx - 0.9 * w, y - 0.2 * h, 2 * w, H - y + 0.2 * h)]
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "najdi_postavy", postavy)
    monkeypatch.setattr(Popisovac, "rozpoznej_dres", lambda s, i, b, natocit=False, cely=False:
                        ("jan fotbalista", "21", "", "", []) if tuple(b) == boxy["jeho"] else (None, None, "", "", []))
    a = akce("Derby", skupiny=["Fotbal"], tymy=[("FC Domaci", "")], popisek="%JMENA%", format_jmena="{jmeno}")
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "t.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return p.zpracuj(N.VSTUP / "t.jpg", znovu=True)["id"]
    finally:
        p.zavri()


def test_po_rucnim_urceni_nezustane_neznama_postava(monkeypatch):
    zid = _fotka(monkeypatch)
    s = K.nacti(zid)["subjekty"]
    tvar = next(i for i, x in enumerate(s) if x["tvar"])
    assert any(x["osoba"] == "jan fotbalista" and not x["tvar"] for x in s) and not s[tvar]["osoba"], s
    d = K.uloz(zid, [{"i": tvar, "co": "osoba", "jmeno": "Jan Fotbalista"}])
    assert not d["kontrola"], d["kontrola"]
    assert [x["osoba"] for x in d["subjekty"]] == ["Jan Fotbalista"], d["subjekty"]
    assert d["popisek"] == "Jan Fotbalista"


def test_postava_jinde_se_dal_hlasi(monkeypatch):
    """Tvář mimo postavu s číslem 21 = nejspíš dva lidé (číslo přečtené špatně) – fotograf se má podívat."""
    zid = _fotka(monkeypatch, posun=-3)
    s = K.nacti(zid)["subjekty"]
    tvar = next(i for i, x in enumerate(s) if x["tvar"])
    d = K.uloz(zid, [{"i": tvar, "co": "osoba", "jmeno": "Jan Fotbalista"}])
    assert d["kontrola"] and len(d["subjekty"]) == 2


def test_tvar_i_vlastni_postava_neni_dvakrat(monkeypatch):
    zid = _fotka(monkeypatch, znamy=True)
    d = K.detail(zid)
    assert not d["kontrola"] and [x["osoba"] for x in d["subjekty"]] == ["Jan Fotbalista"], d
    assert d["popisek"] == "Jan Fotbalista"


def test_dve_postavy_se_stejnym_cislem_se_dal_hlasi(monkeypatch):
    zid = _fotka(monkeypatch, znamy=True, posun=-3)
    assert any("dvakrát" in x["problem"] for x in K.detail(zid)["subjekty"])


# ---- souboj dvou hráčů (snímek 31. 12.): rozměry rámečků podle skutečné fotky 1742 × 1162
TV_MODRY, TV_BILY = (731, 385, 81, 86), (939, 296, 83, 98)
MODRY, BILY = (407, 310, 765, 830), (902, 187, 520, 930)


def _souboj(monkeypatch, tvare, postavy, cisla):
    """cisla: rámeček postavy -> (klíč hráče, přečtené číslo). Tváře i postavy jsou dané, hledá se jen přiřazení."""
    import numpy as np
    osoba("Jan Modry", "Hokej", DATA / "obama.jpg")
    osoba("Petr Bily", "Hokej", DATA / "biden.jpg")
    osoba("Ota Zady", "Hokej", DATA / "obama2.jpg")
    (N.SOUPISKY / "HC Domaci.csv").write_text("28;Jan Modry\n44;Petr Bily\n9;Ota Zady\n", encoding="utf-8")
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "najdi_postavy", lambda i, m=1600: list(postavy))
    monkeypatch.setattr(dresy, "barva_dresu", lambda i, b: None)
    kdo = {i: k for i, (_b, k) in enumerate(tvare)}
    monkeypatch.setattr(Popisovac, "rozpoznej_tvar", lambda s, e, p=0.0: (kdo[int(e[0])], "jista", 0.9) if kdo[int(e[0])]
                        else (None, None, 0.0))
    monkeypatch.setattr(Popisovac, "rozpoznej_dres", lambda s, i, b, natocit=False, cely=False:
                        (*cisla.get(tuple(b), (None, None)), "", "", []))
    p = Popisovac(akce("Derby", skupiny=["Hokej"], tymy=[("HC Domaci", "")], popisek="%JMENA%", format_jmena="{jmeno}"),
                  hlaseni=lambda *_: None)
    monkeypatch.setattr(p.model, "je_sum", lambda e: False)
    tv = [{"box": tuple(map(float, b)), "skore": 0.95, "overeno": True, "emb": np.array([i, 0], np.float32),
           "ostrost": 100.0, "pohled": (0.1, 0.4)} for i, (b, _k) in enumerate(tvare)]
    try:
        return p.analyzuj(np.zeros((1162, 1742, 3), np.uint8), tvare=tv)
    finally:
        p.zavri()


def _hlasene(s):
    return [x for x in s if x["hlavni"] and (x["problem"] or not x["osoba"])]


def test_souboj_spatne_prectene_cislo_neudela_neznameho(monkeypatch):
    """Větší tvář bílého hráče zabrala postavu modrého; z jeho vlastní postavy se přečetlo jen „4“ → „neznámý“."""
    s = _souboj(monkeypatch, [(TV_MODRY, "jan modry"), (TV_BILY, "petr bily")], [MODRY, BILY],
                {MODRY: ("jan modry", "28"), BILY: (None, "4")})
    assert not _hlasene(s), _hlasene(s)
    assert {x["osoba"]: x["box"] for x in s} == {"jan modry": MODRY, "petr bily": BILY}


def test_souboj_neznama_tvar_dostane_sve_cislo(monkeypatch):
    """Bez známých tváří rozhoduje číslo: každá tvář musí dostat číslo ze svého dresu, ne ze sousedova."""
    s = _souboj(monkeypatch, [(TV_MODRY, None), (TV_BILY, None)], [MODRY, BILY],
                {MODRY: ("jan modry", "28"), BILY: ("petr bily", "44")})
    assert {x["osoba"]: x["tvar"]["box"] for x in s} == {"jan modry": TV_MODRY, "petr bily": TV_BILY}


def test_souboj_dalsi_hrac_zady_se_neztrati(monkeypatch):
    zady = (1450, 100, 280, 900)
    tv, cisla = [(TV_MODRY, "jan modry"), (TV_BILY, "petr bily")], {MODRY: ("jan modry", "28"), BILY: (None, "4")}
    s = _souboj(monkeypatch, tv, [MODRY, BILY, zady], {**cisla, zady: (None, "77")})
    assert [x["box"] for x in _hlasene(s)] == [zady] and "77" in _hlasene(s)[0]["problem"]
    s = _souboj(monkeypatch, tv, [MODRY, BILY, zady], {**cisla, zady: ("ota zady", "9")})
    assert {x["osoba"] for x in s if x["hlavni"]} == {"jan modry", "petr bily", "ota zady"}


def test_maly_divak_vzadu_nevezme_postavu(monkeypatch):
    divak = (770, 330, 30, 36)
    s = _souboj(monkeypatch, [(TV_BILY, "petr bily"), (divak, None)], [MODRY, BILY], {BILY: (None, "4")})
    assert next(x for x in s if x["osoba"] == "petr bily")["box"] == MODRY       # jako dosud
