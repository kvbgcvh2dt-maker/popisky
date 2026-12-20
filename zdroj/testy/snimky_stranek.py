"""Ruční pomůcka (není test): snímky všech stránek pro kontrolu vzhledu."""
import shutil
from conftest import N, DATA, osoba, akce
from popisky import server, sprava as S
from popisky.zpracovani import Popisovac


def test_snimky():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    server._zaloz_skupiny()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", popis="prezident", strana="Demokraté")
    S.vytvor_klub("HC Domácí", "Hokej"); S.vytvor_klub("TK Domácí", "Tenis")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "", "klub": "HC Domácí", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Petra Nová", "skupina": "", "klub": "TK Domácí", "cislo": ""})
    a = akce("Hokej Dom", popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", tymy=[("HC Domácí", "")], skupiny=["Hokej"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    for n, f in (("a.jpg", "two_people.jpg"), ("b.jpg", "hokej_fanousci.jpg"), ("c.jpg", "obama.jpg")):
        shutil.copy(DATA / f, N.VSTUP / n)
        p.zpracuj(N.VSTUP / n, znovu=True, nanecisto=True)
    p.zavri()
    srv, port = server.spust_server(0)
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1200)
        for vz in ("svetly", "tmavy"):
            pg.click(f"#vzhledSeg a[data-v='{vz}']"); pg.wait_for_timeout(300)
            for st in ("popsat", "kontrola", "akce", "db", "zapis", "uceni", "nastaveni"):
                pg.click(f"nav a[data-p='{st}']"); pg.wait_for_timeout(700)
                pg.screenshot(path=f"/tmp/snimky/{vz}_{st}.png", full_page=True)
            pg.click("nav a[data-p='db']")
            for tab in ("kluby", "skupiny", "strany", "sdileni"):
                pg.click(f"#dbTabs a[data-tab='{tab}']"); pg.wait_for_timeout(400)
                pg.screenshot(path=f"/tmp/snimky/{vz}_db_{tab}.png", full_page=True)
        pg.click("#lang a[data-l='en']"); pg.wait_for_timeout(600)
        for st in ("popsat", "db", "nastaveni"):
            pg.click(f"nav a[data-p='{st}']"); pg.wait_for_timeout(600)
            pg.screenshot(path=f"/tmp/snimky/en_{st}.png", full_page=True)
        pg.click("#lang a[data-l='cs']"); pg.wait_for_timeout(400)
        pg.evaluate("ukaz('editace')"); pg.wait_for_timeout(900)
        pg.screenshot(path="/tmp/snimky/editace.png", full_page=True)
        pg.click("nav a[data-p='db']"); pg.wait_for_timeout(500); pg.click("#dbTabs a[data-tab='osoby']")
        pg.click("#tab-osoby .toolbar .btn.pri"); pg.wait_for_timeout(500)
        pg.screenshot(path="/tmp/snimky/dlg_osoba.png")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(600); pg.click("#kFotky .it"); pg.wait_for_timeout(900)
        pg.screenshot(path="/tmp/snimky/kontrola_detail.png")
        # nepřeložené klíče
        pg.click("#lang a[data-l='cs']"); pg.wait_for_timeout(400)
        print("CHYBY", chyby)
        b.close()
    srv.shutdown()
