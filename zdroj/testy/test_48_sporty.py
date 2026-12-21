"""1.8.15: sporty v databázi – typ skupiny (tým / jednotlivci / ostatní), sport klubu, nové standardní sporty."""
import pytest
from conftest import N, osoba, akce
from popisky import server, sprava as S, sporty as SP, kontrola as K


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def _skupiny():
    return {s["nazev"]: s for s in S.prehled()["skupiny"]}


def test_standardni_sporty_nova_instalace_i_aktualizace():
    N.nastav_hodnotu("SKUPINY_ZALOZENY", "")
    server._zaloz_skupiny()
    sk = _skupiny()
    for s in ("Politici", "Reportáž", "Hokej", "Fotbal", "Tenis", "Atletika", "Para hokej", "Volejbal", "Plavání"):
        assert s in sk, s
    assert sk["Hokej"]["typ"] == "tym" and sk["Para hokej"]["typ"] == "tym" and sk["Volejbal"]["typ"] == "tym"
    assert sk["Tenis"]["typ"] == "jednotlivci" and sk["Plavání"]["typ"] == "jednotlivci"
    assert sk["Politici"]["typ"] == "jine"
    # dosavadní instalace (1.8.14): má jen staré skupiny, „volejbal“ si už založil sám malými písmeny
    import shutil
    shutil.rmtree(N.TVARE); N.TVARE.mkdir(parents=True)
    for s in ("Politici", "Hokej", "volejbal"):
        (N.TVARE / s).mkdir()
    N.nastav_hodnotu("SKUPINY_ZALOZENY", "ano"); N.nastav_hodnotu("SPORTY_PRIDANE", "")
    server._zaloz_skupiny()
    jmena = sorted(p.name for p in N.TVARE.iterdir())
    assert "Tenis" in jmena and "Atletika" in jmena and "Plavání" in jmena and "Para hokej" in jmena
    assert "volejbal" in jmena and "Volejbal" not in jmena                 # žádná duplicita
    assert "Fotbal" not in jmena                                            # smazané standardní se nevracejí
    shutil.rmtree(N.TVARE / "Tenis"); server._zaloz_skupiny()
    assert not (N.TVARE / "Tenis").exists()                                 # jednou stačí


def test_sport_klubu_odhad_a_nastaveni():
    server._zaloz_skupiny()
    osoba("Marek Kalus", skupina="Hokej")
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno\n11;Marek Kalus\n", encoding="utf-8")
    k = next(x for x in S.prehled()["kluby"] if x["nazev"] == "HC Domácí")
    assert k["sport"] == "Hokej" and k["sport_odhad"]                       # odhad podle hráčů
    S.nastav_sport_klubu("hc domácí", "Para hokej")
    k = next(x for x in S.prehled()["kluby"] if x["nazev"] == "HC Domácí")
    assert k["sport"] == "Para hokej" and not k["sport_odhad"]
    assert _skupiny()["Para hokej"]["klubu"] == 1
    # nový klub rovnou se sportem; vlastní sport (Házená) se stane týmovým sportem
    S.vytvor_klub("TJ Hosté", "Házená")
    assert SP.sport_klubu("TJ Hosté")[0] == "Házená" and _skupiny()["Házená"]["typ"] == "tym"
    # přejmenování a sloučení klubu, přejmenování skupiny
    S.prejmenuj_klub("TJ Hosté", "TJ Hosté Nové")
    assert SP.sport_klubu("TJ Hosté Nové")[0] == "Házená" and not SP.sport_klubu("TJ Hosté")[0]
    S.sluc_kluby("TJ Hosté Nové", "HC Domácí")
    assert SP.sport_klubu("HC Domácí")[0] == "Para hokej"                   # cíl si nechá svůj sport
    S.prejmenuj_skupinu("Para hokej", "Sledge hokej")
    assert SP.sport_klubu("HC Domácí")[0] == "Sledge hokej" and _skupiny()["Sledge hokej"]["typ"] == "tym"
    S.smaz_klub("HC Domácí")
    assert "HC Domácí" not in SP.nacti_kluby()


def test_osoba_v_klubu_dostane_sport_jednotlivci_bez_cisla():
    server._zaloz_skupiny()
    S.vytvor_klub("TK Domácí", "Tenis")
    S.vytvor_klub("HC Domácí", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Petra Nová", "skupina": "", "klub": "TK Domácí", "cislo": ""})
    o = next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Petra Nová")
    assert o["skupina"] == "Tenis" and o["klub"] == "TK Domácí"            # tenistka bez čísla, skupina ze sportu
    S.uloz_osobu(None, {"jmeno": "Karel Rychlý", "skupina": "", "klub": "HC Domácí", "cislo": "17"})
    o = next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Karel Rychlý")
    assert o["skupina"] == "Hokej" and o["cislo"] == "17"
    with pytest.raises(S.Chyba):                                            # u týmového sportu číslo dál chybí
        S.uloz_osobu(None, {"jmeno": "Jan Bezčísla", "skupina": "Hokej", "klub": "HC Domácí", "cislo": ""})
    # typ jde změnit
    S.nastav_typ_skupiny("Tenis", "tym")
    assert _skupiny()["Tenis"]["typ"] == "tym"


def test_skupina_akce_podle_sportu_klubu():
    server._zaloz_skupiny()
    S.vytvor_klub("VK Domácí", "Volejbal"); S.vytvor_klub("VK Hosté", "Volejbal")
    akce("Volejbal Dom", tymy=[("VK Domácí", ""), ("VK Hosté", "")])
    assert K.skupina_akce("Volejbal Dom") == "Volejbal"


def test_sdileni_sportu(tmp_path):
    from popisky import sdileni
    server._zaloz_skupiny()
    S.vytvor_klub("HC Domácí", "Para hokej")
    S.vytvor_skupinu("Házená", "tym")
    S.uloz_osobu(None, {"jmeno": "Karel Rychlý", "skupina": "", "klub": "HC Domácí", "cislo": "17"})
    zipc, _ = sdileni.export_databaze(cil_slozka=tmp_path)
    SP.uloz_kluby({}); SP.uloz_typy({})
    sdileni.sloucit(zipc, provest=True)
    assert SP.sport_klubu("HC Domácí")[0] == "Para hokej" and SP.typ_skupiny("Házená") == "tym"
    SP.nastav_sport_klubu("HC Domácí", "Hokej")                            # moje nastavení zůstane
    sdileni.sloucit(zipc, provest=True)
    assert SP.sport_klubu("HC Domácí")[0] == "Hokej"


def test_zapis_se_sportem():
    from popisky import zapis
    server._zaloz_skupiny()
    tymy = [{"klub": "HC Domácí", "predpona": "D", "pripona": "", "lide": [{"kod": "D11", "jmeno": "Marek Kalus", "post": ""}]},
            {"klub": "HC Hosté", "predpona": "H", "pripona": "", "lide": [{"kod": "H9", "jmeno": "Jan Pomalý", "post": ""}]}]
    r = zapis.uloz(tymy, nahrat=True, akce={"vytvorit": True, "nazev": "Para hokej zápas"}, sport="Para hokej")
    assert SP.sport_klubu("HC Domácí")[0] == "Para hokej" and SP.sport_klubu("HC Hosté")[0] == "Para hokej"
    assert N.nacti_akci(N.AKCE / f"{r['akce']}.txt").skupiny == ["Para hokej"]


def test_databaze_ui_sporty(port):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    server._zaloz_skupiny()
    S.vytvor_klub("TK Domácí", "Tenis"); S.vytvor_klub("HC Domácí", "")
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='db']"); pg.wait_for_timeout(600)
        assert "Kluby a týmy" in pg.inner_text("#dbTabs") and "Skupiny a sporty" in pg.inner_text("#dbTabs")
        pg.click("#dbTabs a[data-tab='kluby']"); pg.wait_for_timeout(300)
        assert pg.locator("#dbKluby .kl[data-k]").count() == 2
        pg.select_option("#dbKluby .kl[data-k='HC Domácí'] select.sp", "Hokej"); pg.wait_for_timeout(700)
        assert SP.sport_klubu("HC Domácí")[0] == "Hokej"
        pg.select_option("#fSportKlub", "Tenis"); pg.wait_for_timeout(200)
        assert pg.locator("#dbKluby .kl[data-k]").count() == 1
        pg.screenshot(path="/tmp/Sp_kluby.png")
        pg.click("#dbTabs a[data-tab='skupiny']"); pg.wait_for_timeout(300)
        t = pg.inner_text("#dbSkupiny")
        assert "Plavání" in t and "Individuální sport" in pg.inner_html("#dbSkupiny")
        pg.screenshot(path="/tmp/Sp_skupiny.png")
        # nová osoba: výběr klubu doplní sport
        pg.click("#dbTabs a[data-tab='osoby']"); pg.click("#tab-osoby .toolbar .btn.pri"); pg.wait_for_selector("#eKl")
        pg.select_option("#eKl", "TK Domácí")
        assert pg.input_value("#eSk") == "Tenis"
        assert not chyby, chyby
        b.close()


def test_odhadnuty_sport_jde_potvrdit(port):
    """Chyba z 2.0.3: u odhadnutého sportu („Hokej ?“) nešlo vybrat stejný sport – nic se neuložilo."""
    from playwright.sync_api import sync_playwright
    from conftest import osoba
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    server._zaloz_skupiny()
    for kl, j in (("HC Domácí", "Marek Kalus"), ("HC Hosté", "Jan Rychlý"), ("HC Třetí", "Petr Pomalý")):
        osoba(j, "Hokej")
        (N.SOUPISKY / f"{kl}.csv").write_text(f"cislo;jmeno\n11;{j}\n", encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
        pg.click("nav a[data-p='db']"); pg.wait_for_timeout(500); pg.click("#dbTabs a[data-tab='kluby']"); pg.wait_for_timeout(300)
        assert "Hokej – odhad" in pg.inner_text("#dbKluby .kl[data-k='HC Domácí']")
        assert "3 klubů" in pg.inner_text("#dbKluby")
        pg.select_option("#dbKluby .kl[data-k='HC Domácí'] select.sp", "Hokej"); pg.wait_for_timeout(700)
        assert SP.nacti_kluby().get("HC Domácí") == "Hokej"
        assert "odhad" not in pg.inner_text("#dbKluby .kl[data-k='HC Domácí']")
        pg.click("#dbKluby .kl[data-k='HC Hosté'] .sp-ok"); pg.wait_for_timeout(700)
        assert SP.nacti_kluby().get("HC Hosté") == "Hokej"
        pg.click("#spPotvrditVse"); pg.wait_for_timeout(800)
        assert SP.nacti_kluby().get("HC Třetí") == "Hokej" and not pg.is_visible("#spPotvrditVse")
        assert not chyby, chyby
        b.close()
