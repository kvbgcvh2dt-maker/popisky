"""Kontrola fotek: potvrzení, přiřazení, nová osoba, oprava omylu, ignorování – a přepis metadat."""
import shutil
import pytest
from conftest import N, DATA, DL, osoba, akce, do_vstupu, meta
from popisky import kontrola as K, sprava as S
from popisky.zpracovani import Popisovac
from popisky.databaze import nacti_naucene


def popis(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


@pytest.fixture
def politika():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    return akce("Zastupitelstvo", popisek="Ostrava – zasedání. [[Na snímku %JMENA%.]] Foto: L. K.",
                format_jmena="{jmeno}", skupiny=["Politici"], klicova_slova=["politika"])


def neznamy(det):
    return next(s for s in det["subjekty"] if s["hlavni"] and not s["osoba"])


def test_nova_osoba_z_kontroly(politika):
    f, = do_vstupu(DATA / "two_people.jpg")
    v = popis(politika, f)
    assert v["kontrola"] and v["popisek"] == "Ostrava – zasedání. Na snímku Barack Obama. Foto: L. K."
    assert [x["id"] for x in K.seznam(jen_kontrola=True)] == [v["id"]]
    det = K.detail(v["id"])
    assert len(det["subjekty"]) == 2 and all(0 <= c <= 1 for s in det["subjekty"] for c in s["b"])
    det = K.uloz(v["id"], [{"i": neznamy(det)["i"], "co": "nova", "jmeno": "Joe Biden",
                             "data": {"skupina": "Politici", "strana": "Demokraté"}}])
    assert det["popisek"] == "Ostrava – zasedání. Na snímku (zleva) Barack Obama a Joe Biden. Foto: L. K."
    m = meta(f)
    assert m["popisek"] == det["popisek"] and m["osoby"] == ["Barack Obama", "Joe Biden"]
    assert "KONTROLA" not in m["klicova_slova"] and "Joe Biden" in m["klicova_slova"]
    assert K.seznam(jen_kontrola=True) == [] and not det["kontrola"]
    o = {x["jmeno"]: x for x in S.prehled()["osoby"]}["Joe Biden"]
    assert o["fotek"] == 1 and o["strana"] == "Demokraté"
    f2, = do_vstupu(DATA / "biden.jpg")
    assert popis(politika, f2)["jmena"] == ["Joe Biden"]                 # příště ho pozná sám


def test_prirazeni_existujici_osoby(politika):
    S.uloz_osobu(None, {"jmeno": "Joe Biden", "skupina": "Politici"})     # v databázi, ale bez fotek
    f, = do_vstupu(DATA / "two_people.jpg")
    v = popis(politika, f)
    det = K.detail(v["id"])
    det = K.uloz(v["id"], [{"i": neznamy(det)["i"], "co": "osoba", "jmeno": "joe biden"}])
    assert "Joe Biden" in det["popisek"] and not det["kontrola"]


def test_oprava_omylu_a_minus(politika):
    S.uloz_osobu(None, {"jmeno": "Jiný Člověk", "skupina": "Politici"})
    f, = do_vstupu(DATA / "obama2.jpg")
    v = popis(politika, f)
    det = K.detail(v["id"])
    s = next(x for x in det["subjekty"] if x["osoba"] == "Barack Obama")
    det = K.uloz(v["id"], [{"i": s["i"], "co": "osoba", "jmeno": "Jiný Člověk"}])
    assert "Jiný Člověk" in det["popisek"] and "Barack Obama" not in det["popisek"]
    m = meta(f)
    assert m["osoby"] == ["Jiný Člověk"] and "Barack Obama" not in m["klicova_slova"]   # staré jméno zmizí
    assert len(nacti_naucene()["barack obama"]["minus"]) == 1                          # omyl zapamatován


def test_ignorovat_a_hotovo(politika):
    f, = do_vstupu(DL / "t1.jpg")
    v = popis(politika, f)
    assert len(v["kontrola"]) >= 3
    det = K.detail(v["id"])
    det = K.uloz(v["id"], [{"i": neznamy(det)["i"], "co": "ignorovat"}])
    assert det["kontrola"]                                               # zbytek pořád ke kontrole
    det = K.hotovo_zbytek_ignorovat(v["id"])
    assert not det["kontrola"] and "KONTROLA" not in meta(f)["klicova_slova"]
    assert det["popisek"] == "Ostrava – zasedání. Foto: L. K."


def test_potvrzeni_nejiste_shody(politika):
    f, = do_vstupu(DATA / "obama2.jpg")
    v = popis(politika, f)
    z = K.nacti(v["id"])
    s = next(x for x in z["subjekty"] if x["osoba"])                    # nasimuluj nejistou shodu
    s.update(navrh=s["osoba"], osoba=None, problem="nejistá shoda: možná Barack Obama"); K._uloz(z)
    det = K.detail(v["id"])
    assert det["kontrola"] and det["subjekty"][0]["navrh"] == "Barack Obama"
    det = K.uloz(v["id"], [{"i": det["subjekty"][0]["i"], "co": "potvrdit"}])
    assert not det["kontrola"] and "Barack Obama" in det["popisek"]


def test_odebrat_jmeno(politika):
    f, = do_vstupu(DATA / "obama2.jpg")
    v = popis(politika, f)
    det = K.detail(v["id"])
    det = K.uloz(v["id"], [{"i": det["subjekty"][0]["i"], "co": "odebrat"}])
    assert det["kontrola"] and meta(f)["osoby"] == [] and "KONTROLA" in meta(f)["klicova_slova"]


def test_chybne_vstupy(politika):
    f, = do_vstupu(DATA / "obama2.jpg")
    v = popis(politika, f)
    for pr in ([{"i": 99, "co": "osoba", "jmeno": "x"}], [{"i": 0, "co": "osoba", "jmeno": "Neexistuje"}],
               [{"i": 0, "co": "nesmysl"}], [{"i": 0, "co": "nova", "jmeno": "Barack Obama"}]):
        with pytest.raises(K.ChybaKontroly):
            K.uloz(v["id"], pr)
    with pytest.raises(K.ChybaKontroly):
        K.detail("../../nastaveni")


def test_rezim_s_kopiemi(politika):
    f, = do_vstupu(DATA / "two_people.jpg")
    p = Popisovac(politika, hlaseni=lambda *_: None)                     # kopie do hotovo
    v = p.zpracuj(f); p.zavri()
    det = K.detail(v["id"])
    K.uloz(v["id"], [{"i": neznamy(det)["i"], "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    assert meta(N.HOTOVO / "Zastupitelstvo" / f.name)["osoby"] == ["Barack Obama", "Joe Biden"]
    assert meta(f)["osoby"] == []                                        # originál nedotčen


def test_kontrola_zachova_rucni_upravu_popisku(politika):
    """Fotograf popisek po zápisu upravil v Photo Mechanicu – oprava v Kontrole vymění jen jména."""
    from popisky.metadata import ExifTool
    f, = do_vstupu(DATA / "two_people.jpg")
    v = popis(politika, f)
    et = ExifTool(); et.zapis(f, popisek="Ostrava – mimořádné zasedání. Na snímku Barack Obama. Foto: L. K."); et.zavri()
    det = K.detail(v["id"])
    det = K.uloz(v["id"], [{"i": neznamy(det)["i"], "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    assert meta(f)["popisek"] == "Ostrava – mimořádné zasedání. Na snímku (zleva) Barack Obama a Joe Biden. Foto: L. K."
    # text bez jmen, která program zapsal -> popisek nechá být, jména jdou jen do osob a klíčových slov
    et = ExifTool(); et.zapis(f, popisek="Úplně jiný text"); et.zavri()
    K.uloz(v["id"], [{"i": 0, "co": "odebrat"}])
    assert meta(f)["popisek"] == "Úplně jiný text"


def test_jmeno_z_puvodniho_popisku_kontrola_neodebere():
    """Jméno, které fotograf napsal do popisku (bez tváře na fotce), po opravě v Kontrole nezmizí."""
    from popisky.metadata import ExifTool
    S.uloz_osobu(None, {"jmeno": "Petr Starosta", "skupina": "Politici"})
    a = akce("Zastupitelstvo", popisek="", format_jmena="{jmeno}", skupiny=["Politici"])
    f, = do_vstupu(DATA / "two_people.jpg")
    et = ExifTool(); et.zapis(f, popisek="Jednání. [[Na snímku %JMENA%.]] Hostem byl Petr Starosta."); et.zavri()
    v = popis(a, f)
    assert K.nacti(v["id"]).get("z_popisku") == ["petr starosta"] and "Petr Starosta" in meta(f)["osoby"]
    det = K.detail(v["id"])
    K.uloz(v["id"], [{"i": x["i"], "co": "ignorovat"} for x in det["subjekty"] if x["hlavni"]])
    m = meta(f)
    assert "Petr Starosta" in m["osoby"] and "Petr Starosta" in m["klicova_slova"]
