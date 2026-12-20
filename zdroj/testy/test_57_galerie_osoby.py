"""2.0.14: Jedna osoba = jedna složka (sloučení po starších verzích / sdílení) a okno osoby s naučenými tvářemi."""
import shutil, cv2
from conftest import N, DATA, osoba, akce
from popisky import server, sprava as S, kontrola as K
from popisky.databaze import Databaze, nacti_naucene
from popisky.zpracovani import Popisovac


def test_slouceni_slozek_stejne_osoby():
    osoba("Miloš Holaň", "Hokej", DATA / "obama.jpg", DATA / "obama2.jpg", popis="trenér")
    d2 = N.TVARE / "Trenéři" / "Miloš Holaň"; d2.mkdir(parents=True)
    shutil.copy(DATA / "obama.jpg", d2 / "obama.jpg")                    # stejná fotka – nepřesouvá se dvakrát
    shutil.copy(DATA / "obama3.jpg" if (DATA / "obama3.jpg").exists() else DATA / "biden.jpg", d2 / "dalsi.jpg")
    assert len(Databaze().osoby[N.normalizuj("Miloš Holaň")].reference) == 4 and len(S.fotky_osoby("Miloš Holaň")) == 2
    zm = S.sjednot_slozky_osob()
    assert zm and not d2.exists() and not (N.TVARE / "Trenéři").exists()
    assert sorted(S.fotky_osoby("Miloš Holaň")) == ["0.jpg", "1.jpg", "dalsi.jpg"]   # obama.jpg = 0.jpg
    assert len(Databaze().osoby[N.normalizuj("Miloš Holaň")].reference) == 3
    assert S.sjednot_slozky_osob() == []


def test_naucene_tvare_v_okne_osoby_a_zapomenuti():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "a.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); v = p.zpracuj(N.VSTUP / "a.jpg"); p.zavri()
    det = K.detail(v["id"]); nez = next(s for s in det["subjekty"] if s["hlavni"] and not s.get("osoba"))
    K.uloz(v["id"], [{"i": nez["i"], "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    # učení z hotových fotek („Učím se tvář…“) uloží výřez a otisk – tady přímo
    from popisky.databaze import uloz_vyrez, uloz_naucene
    from popisky.tvare import TvarovyModel
    vyrez = K.detail(v["id"]) and cv2.resize(cv2.imread(str(DATA / "biden.jpg"))[60:260, 120:320], (112, 112))
    uloz_vyrez(N.normalizuj("Joe Biden"), "plus", vyrez)
    g = nacti_naucene(); g.setdefault(N.normalizuj("Joe Biden"), {"jmeno": "Joe Biden", "plus": [], "minus": []})["plus"].append(TvarovyModel().otisk_vyrezu(vyrez))
    uloz_naucene(g)
    r = S.naucene_osoby("Joe Biden")
    assert len(r["plus"]) == 1 and r["otisku"] == 1
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 1000})
            ch = []; pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click("nav a[data-p='db']"); pg.wait_for_timeout(800)
            pg.evaluate("editOsoba('Joe Biden'),0"); pg.wait_for_timeout(1200)
            assert pg.locator("#eNauc .plus").count() == 1 and "naučené tváře: 1" in pg.inner_text("#eNaucPocet")
            pg.locator("#dlg").screenshot(path="/tmp/galerie_osoby.png")
            pg.hover("#eNauc .plus"); pg.click("#eNauc .plus .x", timeout=5000); pg.wait_for_timeout(800)
            assert pg.locator("#eNauc .plus").count() == 0
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()
    assert S.naucene_osoby("Joe Biden")["plus"] == [] and not nacti_naucene().get(N.normalizuj("Joe Biden"), {}).get("plus")
    assert S.cesta_vyrezu("Joe Biden", "plus", "../../x") is None
