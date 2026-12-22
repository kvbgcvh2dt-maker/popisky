"""2.7.8: „Kdo je to?“ – při hledání jsou první lidé, kteří do akce patří (divadlo → herci), a shoda ve jméně
má přednost před shodou ve funkci („sed“ → Sedláček, ne místopředseda)."""
import cv2
from conftest import N, DATA, akce, osoba
from popisky import server
from popisky.zpracovani import Popisovac


def test_poradi_v_hledani():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    osoba("Alena Schillerova", "Politici", DATA / "obama.jpg", popis="místopředsedkyně vlády")
    osoba("Karel Havlicek", "Politici", DATA / "obama.jpg", popis="místopředseda vlády")
    osoba("Michal Sedlacek", "Divadlo", DATA / "biden.jpg", popis="herec")
    osoba("Jan Albert", "Politici", DATA / "obama.jpg")
    osoba("Jan Zeman", "Divadlo", DATA / "biden.jpg", popis="herec")
    a = akce("Divadlo Mir", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Divadlo"])
    pp = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    cv2.imwrite(str(N.VSTUP / "x.jpg"), cv2.imread(str(DATA / "two_people.jpg"))); pp.zpracuj(N.VSTUP / "x.jpg", znovu=True); pp.zavri()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 850})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click('nav a[data-p="kontrola"]'); pg.wait_for_selector("#kFotky .it"); pg.click("#kFotky .it"); pg.wait_for_timeout(1200)
            assert "Divadlo" in pg.evaluate("KDET.priorita.skupiny")
            pg.evaluate("()=>{kTvar(KDET.subjekty[0])}"); pg.wait_for_timeout(700)
            vstup = pg.locator(".dlg input[type=text], .dlg input:not([type])").first
            for q, prvni in (("sed", "Michal Sedlacek"), ("jan", "Jan Zeman")):
                vstup.fill(q); pg.wait_for_timeout(300)
                jmena = pg.evaluate("[...document.querySelectorAll('[data-j]')].map(e=>e.dataset.j)")
                assert jmena and jmena[0] == prvni, (q, jmena)
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
