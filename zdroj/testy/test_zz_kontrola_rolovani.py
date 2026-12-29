"""Po 2.9.5: fotka otevřená z níž odrolovaného seznamu Kontroly musí být hned vidět (dřív prázdná stránka) a Zpět vrátí seznam na stejné místo."""
import cv2
import pytest
from conftest import N, DATA, akce
from popisky import server
from popisky.zpracovani import Popisovac

ROL = "()=>document.querySelector('main').scrollTop"
# vidět = prvek je uvnitř viditelné části <main>
VIDET = """s=>{const e=document.querySelector(s), m=document.querySelector('main').getBoundingClientRect(); if(!e)return false;
  const r=e.getBoundingClientRect(); return r.height>0&&r.top>=m.top-1&&r.top<m.bottom-40}"""


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_detail_nahore_a_zpet_na_misto(port, prohlizec):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    obr = cv2.imread(str(DATA / "two_people.jpg"))
    for i in range(24):
        cv2.imwrite(str(N.VSTUP / f"f{i:02}.jpg"), obr[i * 2:])   # jiný ořez = jiná fotka (id je z obrazu)
        p.zpracuj(N.VSTUP / f"f{i:02}.jpg", znovu=True)
    p.zavri()
    with sync_playwright() as pw:
        b = getattr(pw, prohlizec).launch(); pg = b.new_page(viewport={"width": 1250, "height": 800})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_selector("#kFotky .it"); pg.wait_for_timeout(500)
        ids = pg.evaluate("()=>KSEZ.map(f=>f.id)"); assert len(ids) == 24
        for zpet in ("tlacitko", "esc", "historie"):
            karta = pg.locator("#kFotky .it").nth(17)
            karta.scroll_into_view_if_needed(); pg.wait_for_timeout(200)
            st = pg.evaluate(ROL); assert st > 300
            karta.locator(".img").click(); pg.wait_for_selector("#kDetail", state="visible"); pg.wait_for_timeout(700)
            assert pg.evaluate(ROL) == 0
            assert pg.evaluate(VIDET, "#kFoto") and pg.evaluate(VIDET, "#kHotovoBtn")
            if zpet == "tlacitko":
                pg.locator("#kDetail button[data-t='k_zpet']").first.click()
            elif zpet == "esc":
                pg.keyboard.press("Escape")
            else:
                pg.go_back()
            pg.wait_for_selector("#kSeznam", state="visible"); pg.wait_for_timeout(700)
            assert abs(pg.evaluate(ROL) - st) < 3, zpet
        # po přechodu na jinou fotku se Zpět posune k té naposledy otevřené
        pg.evaluate("id=>kOtevri(id)", ids[17]); pg.wait_for_timeout(500)
        pg.evaluate("id=>kOtevri(id)", ids[0]); pg.wait_for_timeout(500)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(800)
        assert pg.evaluate("""id=>{const m=document.querySelector('main').getBoundingClientRect(),
            r=[...document.querySelectorAll('#kFotky .it')].find(x=>x.dataset.id===id).getBoundingClientRect();
            return r.bottom>m.top&&r.top<m.bottom}""", ids[0])
        assert not chyby, chyby
        b.close()
