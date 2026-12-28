"""1.8.7: soupiska ze zápisu o utkání (PDF / fotka) -> Code Replacements, nahrání do databáze, popisek zápasu."""
import shutil
import pytest
from conftest import N, DATA
from popisky import zapis as Z, server


def test_fotbalovy_zapis_pdf():
    slova, zpusob = Z.extrahuj_slova(DATA / "zapis_fotbal.pdf")
    r = Z.navrh(slova)
    A, B = r["tymy"]
    assert A["nazev"] == "FK Teplice" and B["nazev"].startswith("Bohemians")
    assert A["pripona"] == "z Teplic"
    hraci_a = {o["cislo"]: o["jmeno"] for o in A["lide"] if o["cislo"]}
    hraci_b = {o["cislo"]: o["jmeno"] for o in B["lide"] if o["cislo"]}
    assert hraci_a["29"] == "Matouš Trmal" and hraci_a["31"] == "Kryštof Lichtenberg" and hraci_a["17"] == "John Auta"
    assert hraci_b["23"] == "Tomáš Frühwald" and hraci_b["71"] == "Jakub Šiman"
    assert len(hraci_a) == 22 and len(hraci_b) == 22                 # i druhá strana PDF ve správném sloupci
    assert not any(o["jmeno"].startswith("Pulkrab") for o in A["lide"])   # střelci nejsou hráči navíc
    tr = {o["post"]: o["jmeno"] for o in A["lide"] if not o["cislo"]}
    assert tr["trenér"] == "Zdenko Frťala" and tr["asistent trenéra"] == "Jan Rezek"
    kody = {o["kod"] for o in B["lide"]}
    assert len(kody) == len(B["lide"])                                 # kódy se neopakují (Hejkal, Hašek)
    assert r["info"]["kolo"] == "1" and r["info"]["datum"] == "25.7.2026"
    assert Z.text_cr(A["lide"][0], A["pripona"]) == "Matouš Trmal z Teplic"


def test_hokejovy_zapis_fotka():
    if not shutil.which("tesseract"):
        pytest.skip("bez OCR")
    slova, _z = Z.extrahuj_slova(DATA / "zapis_hokej.jpg")
    r = Z.navrh(slova)
    A, B = r["tymy"]
    a = {o["cislo"]: o for o in A["lide"]}
    b = {o["cislo"]: o for o in B["lide"]}
    assert len(a) >= 18 and len(b) >= 18
    assert a["60"]["jmeno"] == "Maksim Zhukov" and a["60"]["post"] == "brankář"
    assert b["57"]["post"] == "brankář" and b["38"]["jmeno"].endswith("Salonen")
    assert "Zl" in B["nazev"] and B["pripona"].startswith("ze Zl")


def test_pripony_a_predpony():
    assert Z.pripona("Rytíři Kladno") == "z Kladna" and Z.pripona("Berani Zlín") == "ze Zlína"
    assert Z.pripona("HC Oceláři Třinec") == "z Třince" and Z.pripona("Valašský hokejový klub") == ""
    assert Z.predpona("Rytíři Kladno") == "K" and Z.predpona("Kometa Brno", {"B"}) != "B"
    lide = [{"cislo": "", "jmeno": "Stanislav Hejkal", "post": "asistent trenéra"},
            {"cislo": "", "jmeno": "Ivan Hašek", "post": "asistent trenéra"}, {"cislo": "", "jmeno": "X Y", "post": "trenér"}]
    assert Z.kody_lidi(lide, "P") == ["PAH", "PAHA", "PT"]


def test_ulozit_nahrat_a_popisek(tmp_path):
    tymy = [{"klub": "FK Teplice", "predpona": "T", "pripona": "z Teplic", "lide": [
        {"kod": "T29", "jmeno": "Matouš Trmal", "post": "", "zahrnout": True},
        {"kod": "T1", "jmeno": "Jan Brankář", "post": "brankář", "zahrnout": True},
        {"kod": "TT", "jmeno": "Zdenko Frťala", "post": "trenér", "zahrnout": True},
        {"kod": "T5", "jmeno": "Vynechaný Hráč", "post": "", "zahrnout": False}]}]
    r = Z.uloz(tymy, nahrat=True, akce={"vytvorit": True, "nazev": "Teplice - Bohemians",
                                         "popisek": "Zápas: Teplice - Bohemians, %DATUM%. %JMENA%", "mesto": "Teplice"}, cil=tmp_path / "kody.txt")
    txt = open(r["soubor"], encoding="utf-8").read()
    assert txt.splitlines() == ["T29\tMatouš Trmal z Teplic", "T1\tbrankář Jan Brankář z Teplic", "TT\ttrenér Zdenko Frťala z Teplic"]
    from popisky.databaze import Databaze
    db = Databaze()
    assert db.osoba("Matouš Trmal").kod == "T29" and db.osoba("Zdenko Frťala").popisy.get("cs") == "trenér"
    a = N.nacti_akci(N.AKCE / "Teplice - Bohemians.txt")
    assert [k for k, _ in a.tymy] == ["FK Teplice"] and a.format_jmena == "{pm}" and a.mesto == "Teplice"
    with pytest.raises(ValueError):
        Z.uloz([{"klub": "", "lide": []}])


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_obrazovka_soupisky(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
        pg.click("nav a[data-p='zapis']"); pg.wait_for_timeout(400)
        pg.set_input_files("#zpSoubor", str(DATA / "zapis_fotbal.pdf")); pg.wait_for_timeout(2500)
        assert "T29\tMatouš Trmal z Teplic" in pg.inner_text("#zpText")
        pg.fill("input[data-ti='0'][data-k='predpona']", "X"); pg.wait_for_timeout(200)
        assert "X29\tMatouš Trmal z Teplic" in pg.inner_text("#zpText")
        assert not pg.is_checked("#zpAkce") and not pg.is_visible("#zpAkceNazev")   # výchozí: bez popisku
        pg.check("#zpAkce"); assert pg.is_visible("#zpAkceNazev")
        pg.click("text=Uložit a nahrát do databáze"); pg.wait_for_timeout(1500)
        from popisky.databaze import Databaze
        assert Databaze().osoba("Matouš Trmal").kod == "X29"
        assert (N.AKCE / "FK Teplice - Bohemians Praha.txt").exists()
        assert not chyby, chyby
        b.close()


def test_trener_bez_cisla_skupina_a_klub():
    from popisky.pm import import_kodu
    from popisky import sprava as S
    from popisky.databaze import Databaze
    import_kodu("V12\tSamuel Kňažko z Vítkovic\nVTB\ttrenér brankářů Martin Prusek z Vítkovic\nV\tMichael Nazad z Vítkovic\n",
                "HC Vítkovice Ridera.txt")
    r = S.hromadne(["Martin Prusek", "Michael Nazad", "Samuel Kňažko"], {"skupina": "Hokej"})
    assert r["upraveno"] == 3 and not r["chyby"]
    db = Databaze()
    assert db.osoba("Martin Prusek").skupina == "Hokej" and db.osoba("Martin Prusek").klub == "HC Vítkovice Ridera"
    assert db.osoba("Martin Prusek").funkce("cs") == "trenér brankářů"
    # nový trenér bez čísla přes formulář
    S.uloz_osobu(None, {"jmeno": "Luděk Krayzel", "klub": "HC Vítkovice Ridera", "popis": "asistent trenéra", "skupina": "Hokej"})
    o = Databaze().osoba("Luděk Krayzel")
    assert o.klub == "HC Vítkovice Ridera" and not o.cislo
    # přejmenování trenéra z kódů
    S.uloz_osobu("Michael Nazad", {"jmeno": "Michael Názad"}, cast=["jmeno"])
    db = Databaze()
    assert db.osoba("Michael Názad") and not db.osoba("Michael Nazad")


def test_velke_pismeno_na_zacatku_vety():
    from popisky.zpracovani import vypln_popisek as V
    # 2.0.16: velikost písmen se nemění – zapíše se přesně, co fotograf napsal
    assert V("Zápas, Ostrava. %JMENA%", "(zleva) Jan a Petr") == "Zápas, Ostrava. (zleva) Jan a Petr."   # 2.4.1: tečka za jmény
    assert V("Zápas, Ostrava. %JMENA%", "(Zleva) Jan a Petr") == "Zápas, Ostrava. (Zleva) Jan a Petr."
    assert V("Zápas. [[Na snímku %JMENA%.]]", "(Zleva) Jan a Petr") == "Zápas. Na snímku (Zleva) Jan a Petr."
    assert V("Zápas. %JMENA%", "brankář Jan Novák z Domácích") == "Zápas. brankář Jan Novák z Domácích."


def test_oblibene_popisky_a_vychozi_dialog(port):
    import json, urllib.request
    from conftest import akce
    akce("Hokej A"); akce("Fotbal B")
    from test_21_zabezpeceni import hlavicky_aplikace
    rq = lambda c, d: json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{c}", json.dumps(d).encode(), hlavicky_aplikace())).read())
    assert rq("/api/oblibeny_popisek", {"nazev": "Fotbal B", "zap": True})["oblibene"] == ["Fotbal B"]
    st = json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/stav", headers=hlavicky_aplikace(False))).read())
    assert st["oblibene_akce"] == ["Fotbal B"]
    assert rq("/api/oblibeny_popisek", {"nazev": "Fotbal B", "zap": False})["oblibene"] == []


def test_dva_kluby_stejne_pismeno():
    """Vítkovice V i Zlín V: v databázi se nesmíchají; kód V12 v popisku je u zápasu obou týmů nejednoznačný."""
    from popisky.pm import import_kodu, nacti_zkratky
    from popisky.databaze import Databaze
    from popisky import kody as K
    import_kodu("V12\tSamuel Kňažko z Vítkovic\tHC Vítkovice Ridera\nV27\tMarek Hrivík z Vítkovic\tHC Vítkovice Ridera\n"
                "V12\tMikuláš Zbořil ze Zlína\tBerani Zlín\nV57\tbrankář Daniel Huf ze Zlína\tBerani Zlín\n", "zapas.txt")
    db = Databaze()
    assert {j for _c, j, _p in db.soupisky["HC Vítkovice Ridera"]} == {"Samuel Kňažko", "Marek Hrivík"}
    assert {j for _c, j, _p in db.soupisky["Berani Zlín"]} == {"Mikuláš Zbořil", "Daniel Huf"}
    assert nacti_zkratky()["Berani Zlín"] == "V" and nacti_zkratky()["HC Vítkovice Ridera"] == "V"
    assert db.osoba("Mikuláš Zbořil").kod == "V12" and db.osoba("Samuel Kňažko").kod == "V12"
    # v zápase obou týmů je V12 sporné -> nepřiřadí se nikomu; jen v zápase jednoho týmu jasné
    assert K.najdi_v_textu("Radost =V12=", db, {"HC Vítkovice Ridera", "Berani Zlín"}) == []
    assert K.najdi_v_textu("Radost =V12=", db, {"Berani Zlín"}) == ["mikuláš zbořil"]
    assert K.najdi_v_textu("Radost =V57=", db, {"HC Vítkovice Ridera", "Berani Zlín"}) == ["daniel huf"]


def test_zrusit_a_varovani(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='zapis']"); pg.wait_for_timeout(300)
        pg.set_input_files("#zpSoubor", str(DATA / "zapis_fotbal.pdf")); pg.wait_for_timeout(2500)
        assert not pg.is_visible("#zpVarovani")
        pg.click("[data-zal='1']")                         # druhý tým je na vedlejší záložce
        pg.fill("input[data-ti='1'][data-k='predpona']", "T"); pg.wait_for_timeout(200)
        assert pg.is_visible("#zpVarovani") and "„T“" in pg.inner_text("#zpVarovani")
        pg.click("#zpLista button[data-t=zp_zrusit]"); pg.wait_for_timeout(400)
        assert not pg.is_visible("#zpDalsi") and pg.inner_text("#zpTymy") == ""
        b.close()
    assert not list(N.SOUPISKY.glob("*.csv"))
