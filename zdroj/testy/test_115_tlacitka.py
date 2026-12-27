"""2.9.2, prověrka tlačítek: hlášky a okna, které při proklikání celé aplikace neodpovídaly tomu, co tlačítko dělá."""
import contextlib
import pytest
from conftest import N, DATA, osoba
from popisky import server, sprava as S


@contextlib.contextmanager
def stranka_aplikace():
    from playwright.sync_api import sync_playwright
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ"):
        N.nastav_hodnotu(k, "ano")
    srv, port = server.spust_server(0)
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_page(viewport={"width": 1300, "height": 850}, bypass_csp=True)
        pg.set_default_timeout(8000)
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(600)
        yield pg
        b.close()
    srv.shutdown()


@pytest.mark.parametrize("jazyk", ["cs", "hu"])
def test_hlasky_a_prazdna_okna(jazyk):
    N.nastav_hodnotu("JAZYK", jazyk)
    osoba("Jan Pokusný", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    S.vytvor_klub("HC Domácí", "Hokej")
    with stranka_aplikace() as pg:
        hlaska = lambda: pg.text_content("#toast")                                                      # noqa: E731
        # nový klub / skupina bez názvu: okno zůstane a řekne proč (dřív se tiše zavřelo a nic nevzniklo)
        for js, pole in (("novyKlub()", "#nkNazev"), ("novaSkupina()", "#nsNazev")):
            pg.evaluate("()=>{ukaz('db'); %s}" % js); pg.wait_for_selector(pole)
            pg.click("#dlg .btn.pri"); pg.wait_for_function("()=>document.querySelector('#toast').textContent.length>3")
            assert pg.is_visible(pole) and hlaska() == pg.evaluate("()=>t('zadej_nazev_obecne')")
            pg.fill(pole, "Zkušební"); pg.click("#dlg .btn.pri"); pg.wait_for_selector(pole, state="hidden")
        assert "Zkušební" in S._kluby() and (N.TVARE / "Zkušební").is_dir()
        # vysypání koše mluví o koši, ne o zmenšení fotek
        S.smaz_fotku("Jan Pokusný", sorted(p.name for p in S._slozka_osoby("Jan Pokusný").glob("*.jpg"))[1])
        pg.evaluate("()=>{vysypatKos()}"); pg.click("#dlg .btn.red, #dlg .btn.dng")
        pg.wait_for_function("()=>document.querySelector('#toast').textContent.includes(t('kos_vysypan',{u:''}).trim())")
        assert not (N.DATABAZE / "kos").exists() or not list((N.DATABAZE / "kos").iterdir())


def test_fotky_v_okne_osoby():
    osoba("Jan Pokusný", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    with stranka_aplikace() as pg:
        pg.evaluate("async()=>{ukaz('db'); await nactiDb(); editOsoba('Jan Pokusný'); return 1}"); pg.wait_for_selector("#eFotky .tit", state="attached")
        assert pg.locator("#eFotky > div").count() == 2
        pg.locator("#eFotky > div").nth(1).hover(); pg.locator("#eFotky .tit").nth(1).click(); pg.wait_for_selector("#eFotky > .tit-on")
        assert "tit-on" in pg.locator("#eFotky > div").nth(1).get_attribute("class")
        pg.locator("#eFotky > div").nth(0).hover(); pg.locator("#eFotky .x").nth(0).click()
        pg.wait_for_function("()=>document.querySelectorAll('#eFotky > div').length===1")
    assert len(list(S._slozka_osoby("Jan Pokusný").glob("*.jpg"))) == 1
    assert len(list((N.DATABAZE / "kos").rglob("*.jpg"))) == 1                                          # do koše, nesmazáno
