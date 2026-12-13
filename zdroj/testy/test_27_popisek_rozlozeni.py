"""Verze 1.5: značky <JMENA>, formát jména „z klubu“ i vlastní, Special Instructions, Reportáž, výchozí nastavení, rozložení."""
import json, shutil
from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import server, sprava as S
from popisky.zpracovani import Popisovac, vypln_popisek, formatuj_jmeno
from popisky.metadata import ExifTool


def test_znacky_ve_vsech_stylech():
    n = {"%DATUM%": "8. prosince 2026", "%MESTO%": "Ostrava"}
    for sab in ("Akce, <DATUM>, <MESTO>. [[Na snímku <JMENA>.]]", "Akce, %DATUM%, %MESTO%. [[Na snímku %JMENA%.]]",
                "Akce, #datum#, #mesto#. [[Na snímku #JMENA#.]]"):
        assert vypln_popisek(sab, "Jan Novák", n) == "Akce, 8. prosince 2026, Ostrava. Na snímku Jan Novák."


def test_zapis_s_instrukcemi_a_formatem_z_klubu():
    S.vytvor_klub("HC Vítkovice Ridera")
    osoba("Barack Obama", "Hokej", DATA / "obama.jpg")
    S.uloz_osobu("Barack Obama", {"klub": "HC Vítkovice Ridera", "cislo": "44"}, cast=["klub", "cislo"])
    a = akce("Reportáž test", popisek="Návštěva, <DATUM>. [[Na snímku <JMENA>.]]", format_jmena="<jmeno> z <klub>",
             instrukce="Nepoužívat bez souhlasu", klicova_slova=["reportáž"])
    a = N.Akce(**{**a.__dict__, "popisek": N.normalizuj_znacky(a.popisek), "format_jmena": N.normalizuj_format(a.format_jmena)})
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "x.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "x.jpg", znovu=True)
    finally:
        p.zavri()
    assert "Na snímku Barack Obama z HC Vítkovice Ridera." in v["popisek"], v
    et = ExifTool()
    try:
        m = et.precti(N.VSTUP / "x.jpg")
    finally:
        et.zavri()
    assert m["pole"].get("instrukce") == "Nepoužívat bez souhlasu" and "reportáž" in m["klicova_slova"]


def test_vlastni_format_a_prazdne_udaje():
    class O: popis = "primátor"; strana = ""; klub = ""; cislo = ""
    assert formatuj_jmeno("<funkce> <jmeno> (<strana>)", O, "Jan Novák") == "primátor Jan Novák"
    assert formatuj_jmeno("<jmeno> z <klub>", O, "Jan Novák") == "Jan Novák"


def test_akce_pres_api_ulozi_vnitrni_znacky():
    srv, port = server.spust_server(0)
    try:
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/akce", json.dumps({
            "nazev": "Api", "popisek": "X <DATUM>. [[Na snímku <JMENA>.]]", "format_jmena": "<jmeno> z <klub>",
            "pole": {"instrukce": "Embargo"}}).encode(), hlavicky_aplikace())
        urllib.request.urlopen(req)
        a = N.nacti_akci(N.AKCE / "Api.txt")
        assert a.popisek == "X %DATUM%. [[Na snímku %JMENA%.]]" and a.format_jmena == "{jmeno} z {klub}" and a.instrukce == "Embargo"
    finally:
        srv.shutdown()


def test_vzor_reportaz_se_doplni_jen_jednou():
    (N.AKCE / "Vzor – reportáž.txt").unlink(missing_ok=True)
    N.odeber_hodnotu("VZORY_PRIDANE")
    server._dopln_vzory()
    assert (N.AKCE / "Vzor – reportáž.txt").exists()
    (N.AKCE / "Vzor – reportáž.txt").unlink()
    server._dopln_vzory()
    assert not (N.AKCE / "Vzor – reportáž.txt").exists()          # smazaný se nevrací
    a = N.nacti_akci(N.PROGRAM / "vzory" / "cs" / "Vzor – reportáž.txt")
    assert a.format_jmena == "{jmeno}" and "%JMENA%" in a.popisek


def test_vychozi_nastaveni_ponecha_osobni():
    N.nastav_hodnotu("JISTA_SHODA", "0.7"); N.nastav_hodnotu("ZNACKY", "##"); N.nastav_hodnotu("OKNO_SIRKA", "1500")
    N.nastav_hodnotu("MOJE_AUTOR", "Lukáš Kaboň"); N.nastav_hodnotu("JAZYK", "sk")
    server.ROZLOZENI.parent.mkdir(parents=True, exist_ok=True); server.ROZLOZENI.write_text('{"sbaleno":["x"]}')
    server._vychozi_nastaveni()
    n = N.nacti_nastaveni()
    assert n["ZNACKY"] == "<>" and float(n["JISTA_SHODA"]) == N.VYCHOZI["JISTA_SHODA"] and "JISTA_SHODA" not in N.nastaveni_explicitni()
    assert n["MOJE_AUTOR"] == "Lukáš Kaboň" and n["JAZYK"] == "sk" and not n.get("OKNO_SIRKA")
    assert not server.ROZLOZENI.exists()


def test_velikost_okna():
    import sys
    sys.path.insert(0, str(N.PROGRAM))
    import app

    class Scr: width, height = 1920, 1080

    class WV: screens = [Scr()]
    N.odeber_hodnotu("OKNO_SIRKA"); N.odeber_hodnotu("OKNO_VYSKA")
    w, h, x, y = app.velikost_okna(WV)
    assert (w, h) == (1728, 972) and x == 96 and y == 54            # ~90 % obrazovky, uprostřed
    N.nastav_hodnotu("OKNO_SIRKA", 1500); N.nastav_hodnotu("OKNO_VYSKA", 900); N.nastav_hodnotu("OKNO_X", 30); N.nastav_hodnotu("OKNO_Y", 20)
    assert app.velikost_okna(WV) == (1500, 900, 30, 20)                 # zapamatovaná
    N.nastav_hodnotu("OKNO_SIRKA", 99999)
    assert app.velikost_okna(WV)[0] == 1728                              # nesmysl → výchozí


def test_rozlozeni_api():
    srv, port = server.spust_server(0)
    try:
        import urllib.request
        u = f"http://127.0.0.1:{port}/api/rozlozeni"
        urllib.request.urlopen(urllib.request.Request(u, json.dumps({"data": {"sbaleno": ["p-akce:h_tymy"], "poradi": {}}}).encode(), hlavicky_aplikace()))
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=hlavicky_aplikace(False))).read())
        assert r["sbaleno"] == ["p-akce:h_tymy"]
    finally:
        srv.shutdown()
