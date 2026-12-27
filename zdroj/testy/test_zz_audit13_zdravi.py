"""2.9.2 – Správa: panely Kluby a soupisky a Zdraví databáze (zdravi.py)."""
import os
import time

import pytest
from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import kvalita as KV, podezrele as PZ, server, sprava as S, zameny, zdravi as ZD


@pytest.fixture(autouse=True)
def bez_provereni():
    PZ.STAV.update(bezi=False, nalezy=None, cas=0)
    yield
    PZ.STAV.update(bezi=False, nalezy=None, cas=0)


def _hrac(jmeno, klub, cislo="", sport="Hokej", fotek=0, popis=""):
    osoba(jmeno, sport, *[DATA / "obama.jpg"] * fotek, popis=popis)
    if cislo:
        S._pridej_na_soupisku(klub, cislo, jmeno)


def _klub(nazev, sport="Hokej"):
    S.vytvor_klub(nazev, sport)


def _dvojice(r):
    return {tuple(sorted((x["zdroj"], x["cil"]))) for x in r}


def test_dvojnici_podle_nazvu():
    for k in ("HC Litvínov", "HC Verva Litvínov", "HC Sparta Praha", "Sparta Praha U20", "HC Slavia Praha", "HC Vitkovice", "Vítkovce"):
        _klub(k)
    _klub("FC Sparta Praha", "Fotbal")
    assert _dvojice(ZD.kluby()["dvojnici"]) == {("HC Litvínov", "HC Verva Litvínov"), ("HC Vitkovice", "Vítkovce")}


def test_dvojnici_souperi_a_spolecni_hraci():
    _klub("HC Domácí"); _klub("HC Domácí Město"); _klub("HC Jiný Název")
    for i in range(1, 5):
        _hrac(f"Hráč Číslo{'abcde'[i]}", "HC Domácí", str(i))
    assert _dvojice(ZD.kluby()["dvojnici"]) == {("HC Domácí", "HC Domácí Město")}
    akce("Derby", tymy=[("HC Domácí", ""), ("HC Domácí Město", "")])                 # hrály proti sobě = dva kluby
    assert not ZD.kluby()["dvojnici"]
    S._zapis_soupisku("HC Jiný Název", S._cti_soupisku("HC Domácí"))                 # stejní hráči pod jiným názvem
    d, = ZD.kluby()["dvojnici"]
    assert _dvojice([d]) == {("HC Domácí", "HC Jiný Název")} and d["spolecnych"] == 4
    # „Nejsou stejné“ se skryje a jde vrátit; nálezy Kvality to nezmění
    pred = KV.kontrola()
    KV.v_poradku(d["klic"])
    r = ZD.kluby()
    assert not r["dvojnici"] and r["skryte"] == [d] and KV.kontrola() == pred
    assert "dvojnici" not in {x["typ"] for x in ZD.prehled()["ukoly"]}
    KV.vrat(d["klic"])
    assert ZD.kluby()["dvojnici"] == [d]


def test_soupiska_komu_co_chybi():
    from popisky import kody
    _klub("HC Test"); _klub("HC Prázdný")
    _hrac("Adam Hotový", "HC Test", "1", fotek=4)
    _hrac("Bedřich Málo", "HC Test", "2", fotek=1)
    _hrac("Cyril Bezfotky", "HC Test", "3")
    _hrac("Dan Bezčísla", "HC Test", fotek=4)
    _hrac("Emil Kouč", "HC Test")
    kody.uloz({"HC Test": {"pripona": "", "osoby": [{"kod": "", "cislo": "", "jmeno": "Dan Bezčísla", "post": "útočník", "pm": ""},
                                                    {"kod": "TT", "cislo": "", "jmeno": "Emil Kouč", "post": "trenér", "pm": ""}]}})
    k = {x["nazev"]: x for x in ZD.kluby()["kluby"]}
    t = k["HC Test"]
    assert (t["hracu"], t["hotovo"], t["sport"]) == (4, 1, "Hokej")
    assert (t["bez_cisla"], t["bez_fotky"], t["malo_fotek"]) == (["Dan Bezčísla"], ["Cyril Bezfotky"], ["Bedřich Málo"])
    assert k["HC Prázdný"]["hracu"] == 0


def test_cas_zmeny_soupisky():
    _klub("HC Test"); _hrac("Adam Hotový", "HC Test", "1")
    p = N.SOUPISKY / "HC Test.csv"
    stary = time.time() - 40 * 86400
    os.utime(p, (stary, stary))
    S._zapis_soupisku("HC Test", S._cti_soupisku("HC Test"))        # synchronizace zapíše totéž = žádná změna
    zmeneno = lambda: ZD.kluby()["kluby"][0]["zmeneno"]             # noqa: E731
    assert abs(zmeneno() - stary) < 2
    S._pridej_na_soupisku("HC Test", "7", "Bedřich Málo")
    assert zmeneno() > time.time() - 60


def test_zdravi_skore_a_poradi():
    for j in ("Adam První", "Bedřich Druhý", "Cyril Třetí", "Dan Čtvrtý"):
        osoba(j, "Politici", DATA / "obama.jpg")
    r = ZD.prehled()
    assert (r["skore"], r["osob"], r["ukoly"], r["foto"]) == (100, 4, [], "neprovereno")
    osoba("Emil Bezfotky", "Politici")
    r = ZD.prehled()
    assert r["skore"] == 80 and r["bez_zavady"] == 4
    assert r["ukoly"] == [{"typ": "bez_fotky", "pocet": 1, "priklady": ["Emil Bezfotky"]}]
    # jedna záměna je náhoda, opakovaná je první na řadě
    z = {"spatne": N.normalizuj("Adam První"), "spravne": N.normalizuj("Dan Čtvrtý"), "zid": "a", "i": 0, "e": "", "m": ""}
    zameny.zapis([z])
    assert ZD.prehled()["skore"] == 80
    zameny.zapis([dict(z, zid="b")])
    r = ZD.prehled()
    assert [x["typ"] for x in r["ukoly"]] == ["zameny", "bez_fotky"] and r["skore"] == 60
    assert r["ukoly"][0]["priklady"] == ["Adam První × Dan Čtvrtý"]
    # podezřelá fotka téhož člověka: osoba se do skóre počítá jen jednou, drobnost (profil) vůbec
    f = {"jmeno": "Adam První", "soubor": "0.jpg", "typ": "foto", "duvody": ["neshoda"], "vaha": 2}
    PZ.STAV["nalezy"] = [dict(f, klic=f"foto|{N.normalizuj('Adam První')}|0.jpg"),
                         dict(f, klic=f"foto|{N.normalizuj('Cyril Třetí')}|0.jpg", jmeno="Cyril Třetí", vaha=1)]
    r = ZD.prehled()
    assert r["foto"] == "hotovo" and r["skore"] == 60 and {x["typ"]: x["pocet"] for x in r["ukoly"]}["foto"] == 1


def test_zdravi_stejne_duplicity_jako_sprava():
    from popisky import duplicity as D
    for j in ("Jan Novotný", "Jan Novotny2", "Novotný Jan", "Petr Svobodník", "Petr Svobodnik", "Karel Jiný"):
        osoba(j, "Politici", DATA / "obama.jpg")
    from popisky.databaze import Databaze
    def dvojice():
        o = Databaze()
        return {frozenset(o.osoby[k].jmeno for k in p) for p in ZD._duplicity(o)}
    assert dvojice() == {frozenset((x["a"], x["b"])) for x in D.najdi()} and len(dvojice()) >= 2
    x = D.najdi()[0]
    D.nejsou_stejni(x["a"], x["b"])
    assert dvojice() == {frozenset((x["a"], x["b"])) for x in D.najdi()}


def test_jen_pro_spravce(monkeypatch):
    import urllib.error
    import urllib.request
    monkeypatch.setattr(server, "_jsem_spravce", lambda: False)
    srv, port = server.spust_server(0)
    try:
        for cesta, data in (("zdravi", None), ("zdravi/kluby", None), ("zdravi/nejsou_dvojnici", b"{}"), ("zdravi/vratit", b"{}")):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/{cesta}", data, hlavicky_aplikace(bool(data))))
            assert e.value.code == 403
    finally:
        srv.shutdown()


def _cekej(pg, vyraz, s=8):
    k = time.time() + s
    while not pg.evaluate(vyraz):
        assert time.time() < k, vyraz
        pg.wait_for_timeout(80)


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_okno(monkeypatch, prohlizec):
    from playwright.sync_api import sync_playwright
    from popisky import spravci as SP
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    monkeypatch.setattr(SP, "jsem_spravce", lambda: True)
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    _klub("HC Litvínov"); _klub("HC Verva Litvínov"); _klub("FC Jinde", "Fotbal")
    _hrac("Adam Hotový", "HC Litvínov", "1", fotek=4)
    _hrac("Cyril Bezfotky", "HC Litvínov", "3")
    _hrac("Dan Druhý", "HC Verva Litvínov", "5", fotek=1)
    srv, port = server.spust_server(0)
    snimky = os.environ.get("SNIMKY")
    try:
        with sync_playwright() as p:
            b = getattr(p, prohlizec).launch(); pg = b.new_page(viewport={"width": 1300, "height": 900}); chyby = []
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.click('nav a[data-p="editace"]')
            pg.wait_for_selector("#zdObsah .zd-s b")
            assert pg.inner_text("#zdObsah .zd-s b") == "67 %"
            if snimky:
                pg.screenshot(path=f"{snimky}/zdravi_{prohlizec}.png")
            # Opravit u osob bez fotky ukáže v Kvalitě jen je
            pg.click('#zdObsah [data-typ="bez_fotky"]')
            _cekej(pg, "document.querySelector('#kvFiltr a.on').dataset.f==='bez_fotky'")
            # Je to v pořádku → skóre se samo přepočítá
            pg.click("#kvSeznam .btn.ghost")
            _cekej(pg, "document.querySelector('#zdObsah .zd-s b').textContent==='100 %'")
            pg.click('#zdObsah [data-typ="dvojnici"]')
            pg.wait_for_selector("#klpSeznam details")
            assert pg.is_visible("#kartaDvojnici") and "HC Verva Litvínov" in pg.inner_text("#klpDvojnici")
            pg.click('#klpSeznam details[data-k="HC Litvínov"] summary b')
            assert "Cyril Bezfotky" in pg.inner_text("#klpSeznam")
            if snimky:
                pg.screenshot(path=f"{snimky}/kluby_{prohlizec}.png")
            pg.select_option("#klpSport", "Fotbal")
            assert pg.locator("#klpSeznam details").count() == 1
            pg.select_option("#klpSport", "*")
            # Nejsou stejní → skryté, jde vrátit
            pg.click('#klpDvojnici [data-op="nejsou_dvojnici"]'); pg.click("#klpSkryte")
            pg.click('#klpDvojnici [data-op="vratit"]')
            pg.wait_for_selector("#klpDvojnici [data-z]")
            # Sloučit přes stejné okno jako v Databázi
            pg.click("#klpDvojnici [data-z]"); pg.click("#dlg .btns .btn.pri")
            _cekej(pg, "document.querySelectorAll('#klpSeznam details').length===2&&document.querySelector('#kartaDvojnici').style.display==='none'")
            assert len(S._kluby()) == 2
            # hráč se otevře k úpravě, Soupiska vede do Databáze
            pg.click('#klpSeznam details[open] .chip') if pg.locator('#klpSeznam details[open] .chip').count() else \
                (pg.click("#klpSeznam details:has-text('Litvínov') summary b"), pg.click("#klpSeznam details[open] .chip"))
            pg.wait_for_selector("#dlg #eJm")
            pg.evaluate("()=>zavriDlg()")
            pg.click("#klpSeznam details:has-text('Litvínov') [data-s]")
            _cekej(pg, "document.querySelector('nav a.on').dataset.p==='db'&&document.querySelector('#fKlub').value.includes('Litvínov')")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
