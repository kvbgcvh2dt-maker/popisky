"""1.8.5: ruční přidání člověka bez tváře, ignorovat všechny, ucho/ruka/logo nejsou tváře,
dav lidí, jeden člověk jen jednou na fotce, příjmení s chybou v OCR, sloučení osob pojmenovaných kódem."""
import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import kontrola as K, sprava as S
from popisky.zpracovani import Popisovac, _najdi_prijmeni


def popis(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


def test_pridat_cloveka_bez_tvare_kliknutim():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Šimon Stránský", "skupina": "Hokej"})
    a = akce("Zápas", popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    f, = do_vstupu(DATA / "obama2.jpg")
    v = popis(a, f)
    assert v["jmena"] == ["Barack Obama"]
    # Stránský stojí zády vlevo od Obamy – fotograf klikne do fotky
    det = K.uloz(v["id"], [{"i": -1, "co": "osoba", "jmeno": "Šimon Stránský", "novy": {"x": 0.0, "y": 0.4, "w": 0.08, "h": 0.12}}])
    assert [s["osoba"] for s in det["subjekty"] if s["osoba"]][-1] == "Šimon Stránský"
    assert det["popisek"] == "Zápas. Na snímku (zleva) Šimon Stránský a Barack Obama."
    assert meta(f)["osoby"] == ["Šimon Stránský", "Barack Obama"]
    # nesmysl v souřadnicích neshodí server
    with pytest.raises(K.ChybaKontroly):
        K.uloz(v["id"], [{"i": -1, "co": "osoba", "jmeno": "Šimon Stránský", "novy": {"x": "a"}}])


def test_ignorovat_vsechny():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Fanoušci", popisek="Fanoušci. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    f, = do_vstupu(DATA / "two_people.jpg")
    v = popis(a, f)
    det = K.hotovo_zbytek_ignorovat(v["id"], vse=True)
    assert not det["kontrola"] and not any(s["osoba"] for s in det["subjekty"])
    assert det["popisek"] == "Fanoušci."


def test_ucho_ruka_logo_nejsou_tvare():
    from popisky.tvare import TvarovyModel
    m = TvarovyModel()
    img = cv2.imread(str(DATA / "hokej_zada.jpg"))                # hráči zády: ucho a lev na dresu soupeře
    neover = [t["box"] for t in m.najdi(img) if not t["overeno"]]
    assert any(abs(b[0] - 1347) < 40 for b in neover) and any(abs(b[0] - 1804) < 60 for b in neover)
    img = cv2.imread(str(DATA / "hokej_lavicka.jpg"))             # podání rukou trenérů
    tv = m.najdi(img)
    assert any(abs(t["box"][0] - 921) < 50 and not t["overeno"] for t in tv)
    assert sum(t["overeno"] for t in tv) >= 6                      # skutečné tváře zůstaly
    # při zpracování se neověřené nálezy vůbec neukážou
    a = akce("Hokej", popisek="%JMENA%", format_jmena="{jmeno}")
    p = Popisovac(a, hlaseni=lambda *_: None)
    s = p.analyzuj(cv2.imread(str(DATA / "hokej_zada.jpg")))
    assert all(x["tvar"] is None or x["tvar"]["overeno"] for x in s)
    p.zavri()


def test_jeden_clovek_jen_jednou_a_dav():
    """Dav fanoušků: nikdo nesmí dostat jméno hráče jen proto, že se trochu podobá; stejné jméno dvakrát nikdy."""
    img = cv2.imread(str(DATA / "hokej_fanousci.jpg"))
    from popisky.tvare import TvarovyModel
    tv = TvarovyModel().najdi(img)
    assert len(tv) >= 20
    a = akce("Hokej", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None)
    # galerie: jeden „hráč“ s otiskem prvního fanouška -> přesně ten se pozná, další podobní ne
    p.galerie = {"hrac": np.stack([tv[0]["emb"]])}
    p.v_akci = {"hrac"}
    s = p.analyzuj(img)
    assert sum(1 for x in s if x["osoba"] == "hrac") <= 1
    assert p._prisneji(tv[0], True) >= 0.05
    p.zavri()


def test_prijmeni_s_chybou_ocr():
    mapa = {"STRANSKY": [("Klub", "šimon stránský")], "STRAKA": [("Klub", "jan straka")], "STRAKY": [("Klub", "b")]}
    assert _najdi_prijmeni("STRANSY", mapa) == [("Klub", "šimon stránský")]       # chybí K
    assert _najdi_prijmeni("STRANSKI", mapa) == [("Klub", "šimon stránský")]
    assert _najdi_prijmeni("TIPSPORT", mapa) is None
    assert _najdi_prijmeni("STRAKO", mapa) is None                                    # dvě možnosti – nehádat


def test_slouceni_osoby_pojmenovane_kodem():
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno;post\n49;Dominik Hrachovina;brankář\n", encoding="utf-8")
    osoba("brankář Dominik Hrachovina z Domácích", "Hokej", DATA / "obama.jpg")
    zm = S.sjednot_nazvy()
    assert "brankář Dominik Hrachovina z Domácích → Dominik Hrachovina" in zm
    from popisky.databaze import Databaze
    db = Databaze()
    assert db.osoba("brankář Dominik Hrachovina z Domácích") is None
    assert db.osoba("Dominik Hrachovina").reference and db.osoba("Dominik Hrachovina").cislo == "49"
