"""2.9.0: jmenovci – „Jakub Lev (Plzeň)“ a „Jakub Lev (České Budějovice)“ jsou dva lidé; poznámka v závorce
je jen v databázi, do popisku, Person Shown ani Photo Mechanicu nejde, a čtení zpět najde správného člověka."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.databaze import Databaze
from popisky.kody import najdi_v_textu, klice_z_person_shown, _text_pm
from popisky.kvalita import _problem_jmena
from popisky.metadata import ExifTool
from popisky.nastaveni import bez_rozliseni
from popisky.zpracovani import Popisovac


def test_bez_rozliseni():
    assert bez_rozliseni("Jakub Lev (Plzeň)") == "Jakub Lev"
    assert bez_rozliseni("Jakub Lev") == "Jakub Lev"
    assert bez_rozliseni("(jen poznámka)") == "(jen poznámka)"
    assert _problem_jmena("Jakub Lev (České Budějovice)") == ""
    assert _text_pm({"post": "brankář", "jmeno": "Jakub Lev (Plzeň)"}, "z Plzně") == "brankář Jakub Lev z Plzně"


def test_popisek_a_metadata_bez_zavorky():
    osoba("Joe Biden (Washington)", "Politici", DATA / "biden.jpg")
    osoba("Joe Biden (Delaware)", "Politici", DATA / "obama.jpg")
    a = akce("Akce", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    cv2.imwrite(str(N.VSTUP / "f.jpg"), cv2.imread(str(DATA / "biden.jpg")))
    zid = p.zpracuj(N.VSTUP / "f.jpg", znovu=True)["id"]; p.zavri()
    z = K.nacti(zid)
    assert any(s.get("osoba") == "joe biden (washington)" for s in z["subjekty"])
    m = ExifTool().precti(N.VSTUP / "f.jpg")
    assert "Joe Biden" in m["popisek"] and "(" not in m["popisek"], m["popisek"]
    assert m["osoby"] == ["Joe Biden"]
    db = Databaze()
    # z textu: dva jmenovci a žádné týmy → nerozhodnutelné → nikdo; z Person Shown: ten, kdo byl na fotce
    assert najdi_v_textu(m["popisek"], db) == []
    assert klice_z_person_shown(m["osoby"], db, z) == ["joe biden (washington)"]


def test_uceni_cte_jmenovce_z_popisku():
    osoba("Joe Biden (Washington)", "Politici", DATA / "biden.jpg")
    osoba("Joe Biden (Delaware)", "Politici", DATA / "obama.jpg")
    db = Databaze()
    assert najdi_v_textu("Na snímku Joe Biden.", db, None, {"joe biden (washington)"}) == ["joe biden (washington)"]
