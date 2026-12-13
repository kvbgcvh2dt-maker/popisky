"""Zvyklosti z Lukášovy šablony Photo Mechanicu: tvar popisku, datum slovy, pole IPTC, Moje údaje."""
import json, subprocess
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import pm
from popisky.metadata import ExifTool
from popisky.zpracovani import Popisovac, datum_slovy

SABLONA = "/mnt/user-data/uploads/c9c9f4ba-Popisek_defaul_pm.XMP"


def exif(f, *tagy):
    return json.loads(subprocess.check_output(["exiftool", "-j", "-charset", "iptc=UTF8", *tagy, str(f)]))[0]


def test_import_lukasovy_sablony():
    et = ExifTool(); r = pm.import_sablony(SABLONA, et); et.zavri()
    assert r["popisek"] == "Modernizace areálu Tatra Trucks, %DATUM%, Kopřivnice. [[Na snímku %JMENA%.]]"
    assert r["format_jmena"] == "{jmeno} ({strana})" and r["zleva"] == "(zleva)"
    assert r["pole"] == {"mesto": "Ostrava", "kraj": "Moravskoslezský", "zeme": "Česká republika", "zdroj": "Deník",
                         "autor": "Lukáš Kaboň", "prava": "Lukáš Kaboň", "nalehavost": "5"}
    assert "Tatra Trucks" in r["klicova_slova"]


def test_cely_postup_jako_v_pm():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", strana="Demokraté")
    N.nastav_hodnotu("MOJE_AUTOR", "Jan Kolega"); N.nastav_hodnotu("MOJE_PRAVA", "Jan Kolega"); N.nastav_hodnotu("MOJE_ZDROJ", "ČTK")
    a = akce("Tatra", popisek="Modernizace areálu Tatra Trucks, %DATUM%, %MESTO%. [[Na snímku %JMENA%.]]",
             format_jmena="{jmeno} ({strana})", mesto="Kopřivnice", kraj="Moravskoslezský", zeme="Česká republika",
             nalehavost="5", klicova_slova=["Tatra Trucks"])
    f, = do_vstupu(DATA / "obama2.jpg")
    subprocess.check_call(["exiftool", "-q", "-overwrite_original", "-DateTimeOriginal=2026:12:08 09:08:04", str(f)])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); v = p.zpracuj(f); p.zavri()
    ocek = "Modernizace areálu Tatra Trucks, 8. prosince 2026, Kopřivnice. Na snímku Barack Obama (Demokraté)."
    assert v["popisek"] == ocek
    m = exif(f, "-IPTC:all", "-XMP-photoshop:all", "-XMP-dc:all", "-XMP-xmpRights:Marked")
    assert m["Caption-Abstract"] == ocek and m["Description"] == ocek
    assert m["City"] == "Kopřivnice" and m["Province-State"] == "Moravskoslezský" and m["Country-PrimaryLocationName"] == "Česká republika"
    assert m["State"] == "Moravskoslezský" and m["Country"] == "Česká republika"
    assert m["Source"] == "ČTK" and m["By-line"] == "Jan Kolega" and m["Creator"] == "Jan Kolega"
    assert m["CopyrightNotice"] == "Jan Kolega" and m["Rights"] == "Jan Kolega" and m["Marked"] in (True, "True")
    assert str(m["Urgency"]).startswith("5")


def test_akce_ma_prednost_pred_mymi_udaji():
    N.nastav_hodnotu("MOJE_ZDROJ", "ČTK")
    a = akce("x", popisek="A", zdroj="Deník", autor="Lukáš Kaboň")
    f, = do_vstupu(DATA / "obama_small.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); p.zpracuj(f); p.zavri()
    m = exif(f, "-IPTC:Source", "-IPTC:By-line")
    assert m["Source"] == "Deník" and m["By-line"] == "Lukáš Kaboň"


def test_bez_data_a_bez_mesta():
    a = akce("y", popisek="Akce, %DATUM%, %MESTO%. [[Na snímku %JMENA%.]]")
    f, = do_vstupu(DATA / "obama_small.jpg")                            # bez EXIF data
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); v = p.zpracuj(f); p.zavri()
    assert v["popisek"] == "Akce."


def test_datum_ve_vsech_jazycich():
    assert datum_slovy("2026:01:05 10:00:00", "cs") == "5. ledna 2026"
    assert datum_slovy("2026:05:31", "sk") == "31. mája 2026"
    assert datum_slovy("2026:12:08", "en") == "8 December 2026"
    assert datum_slovy("2026:12:08", "hu") == "2026. december 8."
    assert datum_slovy("", "cs") == "" and datum_slovy("nesmysl", "cs") == ""


def test_export_sablony_pro_pm_tam_a_zpet():
    a = akce("PM", popisek="X, %DATUM%. [[Na snímku %JMENA%.]]", mesto="Ostrava", zdroj="Deník & spol.",
             autor="Lukáš Kaboň", prava="Lukáš Kaboň", nalehavost="5", klicova_slova=["a"])
    cil = pm.export_sablony(a)
    import xml.dom.minidom; xml.dom.minidom.parse(str(cil))
    et = ExifTool(); r = pm.import_sablony(cil, et); et.zavri()
    assert r["popisek"] == a.popisek and r["pole"]["zdroj"] == "Deník & spol." and r["pole"]["nalehavost"] == "5"
