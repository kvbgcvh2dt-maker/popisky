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
