"""2.9.3: panel „Jak se program učí“ v sekci Učení – zdroje tváří, tempo po týdnech, úspěšnost a co se naučil naposledy."""
import datetime as dt
import json, os, time
import cv2
from conftest import N, DATA, osoba
from popisky import server, samouceni, statistiky as ST, synchronizace as Y, uceni as U
from popisky.databaze import uloz_vyrez

DEN = 86400


def _foto(jmeno, nazev, pred_dny, src="obama.jpg", skupina="Hokej"):
    p = N.TVARE / skupina / jmeno / nazev
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((DATA / src).read_bytes())
    t = time.time() - pred_dny * DEN
    os.utime(p, (t, t))
    return p


def _samo(jmeno, i, pred_dny):
    vid = f"{i:016x}"
    samouceni.SLOZKA.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(samouceni.cesta(vid)), cv2.resize(cv2.imread(str(DATA / "biden.jpg")), (112, 112)))
    samouceni._uloz(samouceni.nacti() + [{"k": N.normalizuj(jmeno), "jmeno": jmeno, "vid": vid, "zid": "z", "i": 0, "cas": time.time() - pred_dny * DEN}])


def _statistiky(ted, pred):
    dnes = dt.date.today()
    tydny = {ST._tyden(dnes): dict(zip(("tvari_poznano", "tvari_nejiste"), ted)),
             ST._tyden(dnes - dt.timedelta(days=35)): dict(zip(("tvari_poznano", "tvari_nejiste"), pred))}
    ST._uloz({"tydny": tydny, "mesice": {}, "celkem": {}})


def _priprav():
    osoba("Adam Prvý", "Hokej", DATA / "obama.jpg", DATA / "obama2.jpg", DATA / "obama_small.jpg")
    _foto("Adam Prvý", "kontrola-aaaaaaaa-0.jpg", 1)
    _foto("Adam Prvý", "kontrola-bbbbbbbb-0.jpg", 15)
    _foto("Bedřich Druhý", "kontrola-cccccccc-1.jpg", 2, "biden.jpg")
    od_kolegy = _foto("Cyril Třetí", "1.jpg", 1, "biden.jpg")
    (N.TVARE / "Hokej" / "Dan Beztváře").mkdir(parents=True)
    Y._cizi_pridej([str(od_kolegy.relative_to(N.DATABAZE))])
    _samo("Bedřich Druhý", 1, 0.01); _samo("Smazaný Člověk", 2, 0.01)
    uloz_vyrez(N.normalizuj("Bedřich Druhý"), "plus", cv2.resize(cv2.imread(str(DATA / "biden.jpg")), (112, 112)))


def test_prehled_uceni():
    _priprav(); _statistiky((87, 13), (60, 40))
    r = U.prehled_uceni()
    assert {z["zdroj"]: (z["celkem"], z["tyden"]) for z in r["zdroje"]} == \
        {"kontrola": (3, 2), "samo": (1, 1), "pm": (1, 1), "fotky": (3, None), "kolegove": (1, None)}
    assert (r["tyden"], r["tyden_lidi"]) == (4, 2)
    assert r["zna"] == {"dobre": 1, "zna": 1, "malo": 1, "nic": 1}
    assert r["uspesnost"] == {"ted": {"procent": 87, "tvari": 100}, "pred": {"procent": 60, "tvari": 100}}
    assert len(r["tydny"]) == U.TYDNU and sum(x["ty"] for x in r["tydny"]) == 4 and sum(x["samo"] for x in r["tydny"]) == 1
    assert {x["jmeno"] for x in r["naposledy"]} == {"Adam Prvý", "Bedřich Druhý"}       # každý jednou, bez kolegových
    assert [x["cas"] for x in r["naposledy"]] == sorted((x["cas"] for x in r["naposledy"]), reverse=True)


def test_malo_dat_a_obnova_zalohy():
    """Z pár tváří se procento neukazuje; po obnově zálohy (všechny soubory najednou) se nehlásí stovky naučených."""
    _statistiky((5, 1), (0, 0))
    assert U.prehled_uceni()["uspesnost"]["ted"] == {"procent": None, "tvari": 6}
    t = time.time() // 60 * 60 - 3600
    for i in range(U.HROMADNE + 5):
        p = _foto(f"Hráč {i:03d}", "kontrola-dddddddd-0.jpg", 0, "obama_small.jpg"); os.utime(p, (t + 1, t + 1))
    r = U.prehled_uceni()
    assert r["tyden"] == 0 and not r["naposledy"] and r["zdroje"][0]["celkem"] == U.HROMADNE + 5


def test_panel_v_okne():
    from playwright.sync_api import sync_playwright
    _priprav(); _statistiky((87, 13), (92, 8))
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    srv, port = server.spust_server(0)
    chyby, spatne = [], []
    try:
        with sync_playwright() as p:
            b = p.webkit.launch()
            pg = b.new_page(viewport={"width": 1300, "height": 1000}, device_scale_factor=2)
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.on("response", lambda r: spatne.append(r.url) if r.status >= 400 else None)
            pg.goto(f"http://127.0.0.1:{port}/?k={server.SPUSTECI_KLIC}"); pg.wait_for_timeout(600)
            pg.evaluate("()=>ukaz('uceni')"); pg.wait_for_selector("#uJakUci .ju-f button")
            t = pg.inner_text("#kartaJakUci")
            assert "87 %" in t and "92 %" in t and "když fotíš nové lidi" in t and "naučených tváří 4, lidí 2" in t, t
            assert pg.locator("#uJakUci .st-graf>div").count() == U.TYDNU
            pg.wait_for_function("()=>[...document.querySelectorAll('.ju-f img')].every(i=>i.naturalWidth>0)")
            if os.environ.get("SNIMKY"):
                pg.locator("#kartaJakUci").screenshot(path=os.environ["SNIMKY"] + "/jak-uci.png")
            pg.click("#juMalo"); pg.wait_for_timeout(700)
            assert pg.evaluate("()=>document.querySelector('#kartaMalo').getBoundingClientRect().top") < 900
            pg.locator(".ju-f button").first.click(); pg.wait_for_selector("#dlg"); assert pg.is_visible("#dlg")
            b.close()
    finally:
        srv.shutdown()
    assert not chyby and not spatne, (chyby, spatne)
