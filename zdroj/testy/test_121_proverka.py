"""Prověrka celého programu po 2.9.3: divné číslo v soupisce, souběžné spuštění synchronizace, dlouhé názvy v malém okně."""
import threading

import pytest
from conftest import N, DATA, akce, osoba
from popisky import server, sprava as S
from popisky.databaze import Databaze, nacti_soupisku


def test_divne_cislo_v_soupisce_neshodi_databazi():
    """„²“ je pro Python číslice, ale int() ho nevezme – jeden takový řádek dřív znepřístupnil celou databázi."""
    p = N.SOUPISKY / "FC Domácí Klub.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("²;Jan Horní\n" + "9" * 5000 + ";Petr Dlouhý\n5;Petr Malý\n07;Karel Nulový\n", encoding="utf-8")
    assert nacti_soupisku(p) == [("5", "Petr Malý", ""), ("7", "Karel Nulový", "")]
    assert Databaze().osoba("Petr Malý").cislo == "5"
    with pytest.raises(S.Chyba):
        S._pridej_na_soupisku("FC Domácí Klub", "²", "Jan Horní")


def test_neuzavrena_uvozovka_v_soupisce_neshodi_databazi():
    p = N.SOUPISKY / "FC Domácí Klub.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('5;Petr Malý\n6;"Honza Horní\n' + "7;Karel Další\n" * 20000, encoding="utf-8")
    assert nacti_soupisku(p)[0] == ("5", "Petr Malý", "")


def test_oprava_dresu_s_divnym_cislem_neplati():
    from popisky import opravy as O
    dobra = {"klub": "FC Domácí Klub", "hraci": [["Petr Malý", "5"]]}
    assert O._platna_data("dres", dobra)
    assert not O._platna_data("dres", {**dobra, "hraci": [["Petr Malý", "²"]]})


def test_synchronizace_se_spusti_jen_jednou():
    vysledky, start = [], threading.Barrier(12)

    def beh():
        start.wait()
        vysledky.append(server._zaber_sync())
    vl = [threading.Thread(target=beh) for _ in range(12)]
    [v.start() for v in vl]
    [v.join() for v in vl]
    try:
        assert vysledky.count(True) == 1
        assert server._zaber_ulohu("popis", lambda: "běží" if server.SYNC.bezi else None) == "běží"
    finally:
        server.SYNC.bezi = False
    server.ULOHA.bezi = True
    try:
        assert not server._zaber_sync() and not server.SYNC.bezi
    finally:
        server.ULOHA.bezi = False


DLOUHY = "Mistrovství České republiky družstev juniorů a juniorek v atletice – finálové kolo"


def test_dlouhy_nazev_popisku_nevytlaci_stranku(monkeypatch):
    """Popsat fotky a Statistiky: dlouhý název popisku dřív odsunul druhou kartu mimo okno."""
    from playwright.sync_api import sync_playwright
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    for k in ("PRUVODCE_HOTOVO", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    akce(DLOUHY, popisek="Utkání, %DATUM%. [[Na snímku %JMENA%.]]", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "a.jpg")
    assert server._zaber_ulohu("popis") is None
    server._popis_bez(DLOUHY, N.VSTUP, True, False, True, False)
    srv, port = server.spust_server(0)
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_page(viewport={"width": 940, "height": 640})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
        for jz in ("cs", "hu"):
            pg.evaluate("j=>document.querySelector(`#lang a[data-l=${j}]`).click()", jz)
            for st, karta in (("popsat", "#psK2"), ("statistiky", "#stAkce")):
                pg.evaluate("s=>ukaz(s)", st)
                if st == "statistiky":
                    pg.wait_for_function("()=>document.querySelectorAll('#stAkce tr').length>1")
                for sirka in (940, 1100, 1300):
                    pg.set_viewport_size({"width": sirka, "height": 640}); pg.wait_for_timeout(80)
                    r = pg.evaluate("""k=>{const m=document.querySelector('main'), e=document.querySelector(k), o=e.closest('.card').getBoundingClientRect();
                        return [m.scrollWidth-m.clientWidth, o.right-m.getBoundingClientRect().right, e.parentElement.scrollWidth-e.parentElement.clientWidth]}""", karta)
                    assert r[0] <= 1 and r[1] < 0 and r[2] <= 1, (jz, st, sirka, r)
        b.close()
    srv.shutdown()


def test_druhe_schvaleni_zapisu_z_mobilu_neprepise_uspech(monkeypatch):
    from popisky import zapis as ZA, zapis_mobil as ZM
    monkeypatch.setattr(ZA, "uloz_soupisku", lambda d: pytest.fail("podruhé se nesmí ukládat"))
    ZM._zapis_vysledek("a" * 16, True)
    ZM._schval({"zid": "a" * 16, "druh": "schvaleni", "kdy": 0, "data": {}})
    assert ZM._vysledky()["a" * 16]["ok"] is True
