"""1.6.1: univerzální program – oblíbené hodnoty, rozpracovaný popisek, vlastní značky, čísla dresů jako volba,
standardní skupiny, univerzální vzory (a výměna starých), export „Vše“, žádné osobní údaje v programu."""
import json
from pathlib import Path
import re
import shutil
import urllib.error
import urllib.request

import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, hlavicky_aplikace
from popisky import server, oblibene as O
from popisky.zpracovani import vypln_popisek


def _api(port, cesta, data=None):
    if data is None:
        return json.loads(urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}{cesta}", headers=hlavicky_aplikace(False))).read())
    return json.loads(urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())).read())


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_oblibene_a_naposledy_pouzite(port):
    O.SOUBOR.unlink(missing_ok=True)
    akce("Vzor – politika", mesto="Vzorov")                     # vzory se do posledních nepočítají
    akce("Starý", mesto="Opava", kraj="Moravskoslezský", zeme="Česká republika", zdroj="Redakce A")
    d = O.nacti()
    assert d["pole"]["mesto"]["posledni"] == ["Opava"] and d["mesta"]["Opava"]["kraj"] == "Moravskoslezský"
    # uložení popisku přes API zapíše hodnoty jako naposledy použité
    _api(port, "/api/akce", {"nazev": "Nový", "popisek": "X", "pole": {"mesto": "Ostrava", "kraj": "Moravskoslezský", "zeme": "Česká republika"}})
    d = _api(port, "/api/oblibene")
    assert d["pole"]["mesto"]["posledni"][:2] == ["Ostrava", "Opava"]
    d = _api(port, "/api/oblibene", {"pole": "zdroj", "hodnota": "  Redakce   B ", "oblibena": True})
    assert d["pole"]["zdroj"]["oblibene"] == ["Redakce B"]
    d = _api(port, "/api/oblibene", {"pole": "zdroj", "hodnota": "redakce b", "oblibena": False})
    assert d["pole"]["zdroj"]["oblibene"] == []
    for spatne in ({"pole": "FileName", "hodnota": "x"}, {"pole": "mesto", "hodnota": "   "}):
        with pytest.raises(urllib.error.HTTPError):
            _api(port, "/api/oblibene", spatne)
    # poškozený soubor program neshodí
    O.SOUBOR.write_text('{"pole": {"mesto": {"oblibene": "nesmysl", "posledni": [1, null, "Brno"]}}, "mesta": []}')
    d = O.nacti()
    assert d["pole"]["mesto"]["posledni"] == ["Brno"] and d["pole"]["mesto"]["oblibene"] == [] and d["mesta"] == {}


def test_rozpracovany_popisek(port):
    assert _api(port, "/api/koncept")["koncept"] is None
    _api(port, "/api/koncept", {"zaklad": "", "data": {"nazev": "Rozdělaný", "popisek": "Text %DATUM%"}})
    k = _api(port, "/api/koncept")["koncept"]
    assert k["zaklad"] == "" and k["data"]["popisek"] == "Text %DATUM%"
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/koncept", {"zaklad": "", "data": {"x": "a" * 300_000}})
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/koncept", {"zaklad": "", "data": "nesmysl"})
    _api(port, "/api/akce", {"nazev": "Rozdělaný", "popisek": "Text %DATUM%"})      # uložení koncept smaže
    assert _api(port, "/api/koncept")["koncept"] is None
    _api(port, "/api/koncept", {"zaklad": "A", "data": {"a": 1}})
    _api(port, "/api/koncept", {"smazat": True})
    assert _api(port, "/api/koncept")["koncept"] is None


def test_vlastni_znacky(port):
    _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": "$$"})
    assert N.normalizuj_znacky("Akce, $DATUM$. [[Na snímku $JMENA$.]] <MESTO>") == "Akce, %DATUM%. [[Na snímku %JMENA%.]] %MESTO%"
    _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": "«»"})
    assert vypln_popisek(N.normalizuj_znacky("«JMENA»"), "Jan Novák", {}) == "Jan Novák"
    for spatne in ("{}", "ab", "<<<", "", "\n\n", "[]"):
        with pytest.raises(urllib.error.HTTPError):
            _api(port, "/api/nastaveni", {"klic": "ZNACKY", "hodnota": spatne})


def test_cisla_dresu_jako_volba(port):
    _api(port, "/api/akce", {"nazev": "Politika", "popisek": "X", "dresy": False, "tymy": [{"klub": "HC A", "barva": ""}]})
    a = N.nacti_akci(N.AKCE / "Politika.txt")
    assert a.tymy == [] and not a.dresy
    _api(port, "/api/akce", {"nazev": "Hokej", "popisek": "X", "dresy": True, "tymy": []})
    a = N.nacti_akci(N.AKCE / "Hokej.txt")
    assert a.dresy and _api(port, "/api/akce?nazev=Hokej")["dresy"] is True


def test_standardni_skupiny_jednou():
    for s in ("Politici", "Hokej", "Fotbal", "Reportáž"):
        shutil.rmtree(N.TVARE / s, ignore_errors=True)
    N.odeber_hodnotu("SKUPINY_ZALOZENY")
    server._zaloz_skupiny()
    from popisky.databaze import Databaze
    assert {"Politici", "Hokej", "Fotbal", "Reportáž"} <= set(Databaze().skupiny())
    (N.TVARE / "Reportáž").rmdir()                     # smazaná skupina se nevrací
    server._zaloz_skupiny()
    assert not (N.TVARE / "Reportáž").exists()


def test_stare_vzory_se_vymeni_za_univerzalni():
    for f in N.AKCE.glob("*.txt"):
        f.unlink()
    for f in (N.PROGRAM / "vzory" / "_puvodni" / "cs").glob("*.txt"):
        shutil.copy(f, N.AKCE / f.name)
    upraveny = N.nacti_akci(N.AKCE / "Vzor – fotbal.txt")
    upraveny.popisek = "Můj fotbal %DATUM%"
    N.uloz_akci(upraveny, N.AKCE / "Vzor – fotbal.txt")
    server._dopln_vzory("cs")
    h = N.nacti_akci(N.AKCE / "Vzor – hokej.txt")
    assert "Ostrava" not in (N.AKCE / "Vzor – hokej.txt").read_text() and h.tymy == [] and h.dresy and h.mesto == ""
    assert N.nacti_akci(N.AKCE / "Vzor – fotbal.txt").popisek == "Můj fotbal %DATUM%"       # upravený zůstal
    assert not N.nacti_akci(N.AKCE / "Vzor – reportáž.txt").dresy


def test_program_neobsahuje_osobni_udaje():
    """Výchozí texty, vzory a příklady jsou univerzální – jméno autora jen v informacích o aplikaci."""
    html = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    bez_autora = html.replace("© 2026 Lukáš Kaboň", "").replace("info@lukaskabon.cz", "")
    for zakazane in ("Lukáš", "Kaboň", "Deník", "MAFRA"):
        assert zakazane not in bez_autora, zakazane
    for f in list((N.PROGRAM / "vzory").glob("[a-z][a-z]/*.txt")) + list((N.PROGRAM / "popisky").glob("*.py")):
        t = f.read_text(encoding="utf-8")
        for zakazane in ("Lukáš", "Kaboň", "Deník", "Ostrava", "Vítkovice", "Baník"):
            assert zakazane not in t, (f.name, zakazane)


def test_okno_oblibene_koncept_export(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    akce("Starý", mesto="Opava", kraj="Moravskoslezský", zeme="Česká republika")
    O.SOUBOR.unlink(missing_ok=True)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
        # nový popisek: kraj a země z posledně použitých, po výběru města se doplní
        pg.click("text=+ Nový popisek"); pg.wait_for_timeout(600); pg.evaluate("document.querySelectorAll('#p-akce .ak-sek').forEach(x=>x.classList.add('open'))")   # 2.3.0: sekce
        assert pg.input_value("#pKraj") == "Moravskoslezský" and pg.input_value("#pZeme") == "Česká republika"
        pg.fill("#pKraj", ""); pg.fill("#pMesto", "Opava"); pg.dispatch_event("#pMesto", "change")
        assert pg.input_value("#pKraj") == "Moravskoslezský"
        pg.click("#hv_mesto"); pg.wait_for_timeout(300)
        assert pg.inner_text("#hv_mesto") == "★" and O.nacti()["pole"]["mesto"]["oblibene"] == ["Opava"]
        # rozpracovaný popisek přežije zavření okna
        pg.fill("#aNazev", "Rozdělaná akce"); pg.evaluate("t=>aPopisekNastav(t)", "Ještě nedopsáno <DATUM>"); pg.dispatch_event("#aEditor", "input"); pg.wait_for_timeout(1200)
        pg.reload(); pg.wait_for_timeout(800)
        pg.click("text=+ Nový popisek"); pg.wait_for_timeout(700)
        assert pg.input_value("#aNazev") == "Rozdělaná akce" and "nedopsáno" in pg.input_value("#aPopisek")
        assert pg.is_visible("#konceptBar")
        pg.click("#konceptBar a"); pg.wait_for_timeout(700)
        assert pg.input_value("#aNazev") == "" and not pg.is_visible("#konceptBar")
        # sport: týmy jsou schované, dokud se nezapnou čísla dresů
        pg.evaluate("document.querySelectorAll('#p-akce .ak-sek').forEach(x=>x.classList.add('open'))")
        assert not pg.is_visible("#aTymy + button")
        pg.click("label:has(#aDresy)"); assert pg.is_visible("#aTymy + button")
        # export databáze: „Vše“ přepíná všechny skupiny
        pg.click("nav a[data-p=db]"); pg.click("#dbTabs a[data-tab=sdileni]"); pg.wait_for_timeout(400)
        pg.click("#expSkupiny .chip.vse")
        assert pg.eval_on_selector_all("#expSkupiny .chip.on[data-v]", "e=>e.length") == 0
        pg.click("#expSkupiny .chip.vse")
        vse = pg.eval_on_selector_all("#expSkupiny .chip[data-v]", "e=>e.map(x=>x.dataset.v)")
        assert {"Politici", "Reportáž"} <= set(vse) and pg.eval_on_selector_all("#expSkupiny .chip.on[data-v]", "e=>e.length") == len(vse)
        # vlastní značky v editoru
        pg.click("nav a[data-p=akce]"); pg.wait_for_timeout(600); pg.evaluate("document.querySelectorAll('#p-akce .ak-sek').forEach(x=>x.classList.add('open'))")
        pg.evaluate("t=>aPopisekNastav(t)", "Akce <DATUM>, <JMENA>")
        pg.select_option("#aZnacky", "*"); pg.wait_for_timeout(200)
        pg.fill("#dlgZ1", "$"); pg.fill("#dlgZ2", "$"); pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
        assert pg.input_value("#aPopisek") == "Akce $DATUM$, $JMENA$" and N.nacti_nastaveni()["ZNACKY"] == "$$"
        assert not chyby, chyby
        b.close()


def test_soubezny_zapis_nastaveni_nic_neztrati():
    """Server zapisuje nastavení z více vláken – žádná hodnota se nesmí ztratit."""
    import threading
    chyby = []

    def pis(i):
        try:
            for j in range(15):
                N.nastav_hodnotu(f"TEST_{i}", f"hodnota {j}")
                N.nacti_nastaveni()
        except Exception as e:
            chyby.append(e)
    vlakna = [threading.Thread(target=pis, args=(i,)) for i in range(12)]
    [v.start() for v in vlakna]
    [v.join() for v in vlakna]
    obsah = N.NASTAVENI_SOUBOR.read_text(encoding="utf-8")
    assert not chyby and all(f"TEST_{i} = hodnota 14" in obsah for i in range(12)), obsah
    assert not list(N.NASTAVENI_SOUBOR.parent.glob("nastaveni.txt.*.tmp"))
    for i in range(12):
        N.odeber_hodnotu(f"TEST_{i}")


XMP_KOLEGA = """<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="XMP Core 6.0.0">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:plus="http://ns.useplus.org/ldf/xmp/1.0/"
    xmlns:photomechanic="http://ns.camerabits.com/photomechanic/1.0/"
   photoshop:City="Praha" photoshop:Country="Česká republika" photoshop:Headline="Mládě hrocha, ZOO Praha"
   photoshop:DateCreated="2026-12-09T10:50:59+01:00" xmp:CreateDate="2026-12-09T10:50:59+01:00"
   plus:DataMining="http://ns.useplus.org/ldf/vocab/DMI-UNSPECIFIED" photomechanic:Prefs="-1:-1:-1:-00001" photomechanic:PMVersion="2026.6.9175">
   <dc:subject><rdf:Bag><rdf:li>ZOO</rdf:li><rdf:li>hroch</rdf:li></rdf:Bag></dc:subject>
   <dc:description><rdf:Alt><rdf:li xml:lang="x-default">V pražské ZOO se 8. listopadu 2026 narodilo mládě hrocha. Na snímku z 9. prosince je Hroch obojživelný ve svém vnitřním výběhu.</rdf:li></rdf:Alt></dc:description>
   <dc:creator><rdf:Seq><rdf:li>Petr Fotograf</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description></rdf:RDF></x:xmpmeta>"""


def test_sablona_kolegy_z_pm(tmp_path):
    """Skutečná šablona kolegy: datum v textu, které není datem focení, zůstane; další pole se zapíšou."""
    from popisky import pm
    from popisky.metadata import ExifTool
    from popisky.zpracovani import Popisovac
    f = tmp_path / "PM_Metadata.XMP"
    f.write_text(XMP_KOLEGA, encoding="utf-8")
    et = ExifTool()
    try:
        r = pm.import_sablony(f, et)
    finally:
        et.zavri()
    assert "se 8. listopadu 2026 narodilo" in r["popisek"] and "%DATUM%" not in r["popisek"]
    assert r["pole"] == {"mesto": "Praha", "zeme": "Česká republika", "autor": "Petr Fotograf"}
    assert r["dalsi"]["XMP-photoshop:Headline"] == "Mládě hrocha, ZOO Praha" and "XMP-plus:DataMining" in r["dalsi"]
    assert not any(k.startswith("XMP-photomech") for k in r["dalsi"])          # interní pole PM se nepřebírají
    a = akce("Kolega ZOO", popisek=r["popisek"] + " [[Na snímku %JMENA%.]]", dalsi=r["dalsi"], mesto="Praha", zeme="Česká republika")
    do_vstupu(DATA / "biden.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "biden.jpg")
    finally:
        p.zavri()
    et = ExifTool()
    try:
        d = json.loads(et.spust("-j", "-G1", "-XMP-photoshop:Headline", "-IPTC:Headline", "-XMP-plus:DataMining", "-XMP-dc:Description",
                                str(N.VSTUP / "biden.jpg")))[0]
    finally:
        et.zavri()
    assert d["XMP-photoshop:Headline"] == "Mládě hrocha, ZOO Praha" == d["IPTC:Headline"]
    assert "Unspecified" in d["XMP-plus:DataMining"] and "8. listopadu 2026" in d["XMP-dc:Description"]
    # datum, které odpovídá dni focení, se značkou nahradí
    assert pm.preved_popisek("Akce, 9. prosince 2026, Praha.", "2026:12:09 10:50:59")["popisek"] == "Akce, %DATUM%, Praha."


def test_headline_nahore_a_se_znackami():
    """Headline je stálé pole nad textem popisku; smí obsahovat <MESTO>, <DATUM> i <JMENA>."""
    from popisky.zpracovani import Popisovac
    from popisky.metadata import ExifTool
    from playwright.sync_api import sync_playwright
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(600)
            pg.click("text=+ Nový popisek"); pg.wait_for_timeout(600); pg.evaluate("document.querySelectorAll('#p-akce .ak-sek').forEach(x=>x.classList.add('open'))")
            pg.fill("#aNazev", "S titulkem"); pg.fill("#aHeadline", "Návštěva, <MESTO>"); pg.fill("#pMesto", "Praha")
            pg.evaluate("t=>aPopisekNastav(t)", "Text <DATUM>. [[Na snímku <JMENA>.]]")
            assert "Návštěva, Praha" in pg.inner_text("#nahled")
            assert "Headline" not in pg.eval_on_selector_all("#aDalsiVyber option", "e=>e.map(x=>x.textContent).join()")
            # pořadí polí jako v PM: klíčová slova, autor, copyright, město…
            poradi = pg.eval_on_selector_all("#aSlova, #pAutor, #pPrava, #pMesto, #pNal, #pInstr", "e=>e.map(x=>x.id)")
            assert poradi == ["aSlova", "pAutor", "pPrava", "pMesto", "pNal", "pInstr"]
            pg.click("text=Uložit popisek"); pg.wait_for_timeout(600)
            b.close()
    finally:
        srv.shutdown()
    a = N.nacti_akci(N.AKCE / "S titulkem.txt")
    assert a.dalsi == {"XMP-photoshop:Headline": "Návštěva, %MESTO%"}
    do_vstupu(DATA / "biden.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "biden.jpg")
    finally:
        p.zavri()
    et = ExifTool()
    try:
        d = json.loads(et.spust("-j", "-G1", "-XMP-photoshop:Headline", "-IPTC:Headline", str(N.VSTUP / "biden.jpg")))[0]
    finally:
        et.zavri()
    assert d["XMP-photoshop:Headline"] == d["IPTC:Headline"] == "Návštěva, Praha"


SABLONY = Path(__file__).parent / "data_xmp"


def test_sablony_agentur_ap_a_epa():
    """Skutečné šablony z AP a EPA: agenturní pole se převezmou, jedinečná ID fotky nikdy, datum ve stylu agentury."""
    from popisky import pm
    from popisky.metadata import ExifTool
    from popisky.zpracovani import Popisovac
    et = ExifTool()
    try:
        ap = pm.import_sablony(SABLONY / "ap.XMP", et)
        epa = pm.import_sablony(SABLONY / "epa.XMP", et)
    finally:
        et.zavri()
    # AP: datum „Thursday, Dec. 10, 2026“ = den focení → značka, styl AP; jedinečná ID ani rozpadlé struktury ne
    assert "%DATUM%" in ap["popisek"] and "Dec. 10" not in ap["popisek"] and ap["jazyk"] == "ap"
    assert "in %MESTO%, Czech Republic" in ap["popisek"]
    assert set(ap["dalsi"]) == {"XMP-photoshop:Category", "XMP-photoshop:AuthorsPosition", "XMP-photoshop:Credit",
                                "XMP-photoshop:CaptionWriter", "XMP-photoshop:Headline", "XMP-photoshop:TransmissionReference", "XMP-dc:Title"}
    assert ap["pole"]["prava"].startswith("Copyright 2026 The Associated Press")
    # EPA: datum v textu není dnem focení (starší šablona) → zůstane, ale styl data se pozná
    assert epa["jazyk"] == "en" and epa["dalsi"]["XMP-photoshop:SupplementalCategories"] == "DIPLOMACY"
    assert epa["dalsi"]["XMP-iptcCore:CountryCode"] == "CZE" and epa["dalsi"]["XMP-dc:Title"] == "CZECH REPUBLIC SLOVAKIA DIPLOMACY"
    # zápis do fotky
    dalsi = dict(ap["dalsi"], **{"XMP-photoshop:SupplementalCategories": "DIPLOMACY, POLITICS", "XMP-iptcCore:CountryCode": "CZE",
                                 "XMP-plus:ImageSupplierImageID": "00000000", "XMP-iptcExt:RegistryItemID": "x"})
    a = akce("AP", popisek=ap["popisek"], dalsi=dalsi, jazyk="ap", mesto="Prague")
    assert "XMP-plus:ImageSupplierImageID" not in N.nacti_akci(N.AKCE / "AP.txt").dalsi
    do_vstupu(DATA / "biden.jpg")
    et = ExifTool()
    try:
        et.spust("-overwrite_original", "-DateTimeOriginal=2026:12:10 18:21:33", str(N.VSTUP / "biden.jpg"))
    finally:
        et.zavri()
    p = Popisovac(N.nacti_akci(N.AKCE / "AP.txt"), hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "biden.jpg")
    finally:
        p.zavri()
    assert "meet in Prague, Czech Republic, Thursday, Dec. 10, 2026. (AP Photo" in v["popisek"], v["popisek"]
    et = ExifTool()
    try:
        d = json.loads(et.spust("-j", "-G1", "-XMP-photoshop:all", "-IPTC:all", "-XMP-plus:all", "-XMP-iptcExt:all", "-XMP-iptcCore:CountryCode",
                                str(N.VSTUP / "biden.jpg")))[0]
    finally:
        et.zavri()
    assert d["XMP-photoshop:Credit"] == d["IPTC:Credit"] == "AP Photo/Jan Fotograf"
    assert d["XMP-photoshop:CaptionWriter"] == "LK" and d["IPTC:Writer-Editor"] == "LK"
    assert d["XMP-photoshop:TransmissionReference"] == "LK103" == d["IPTC:OriginalTransmissionReference"]
    assert d["XMP-photoshop:SupplementalCategories"] == ["DIPLOMACY", "POLITICS"] == d["IPTC:SupplementalCategories"]
    assert d["XMP-iptcCore:CountryCode"] == "CZE" and d["IPTC:By-lineTitle"] == "STF"
    assert not any("ImageSupplierImageID" in k or "Registry" in k for k in d)
