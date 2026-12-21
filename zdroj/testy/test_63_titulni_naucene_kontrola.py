"""2.5.0: titulní fotka osoby, náhled z naučené tváře, smazání naučené tváře = otisky i počet hned sedí,
oprava starých nesouladů při startu, „To není on“ si program zapamatuje, karty bez systémové nabídky."""
import os, shutil, cv2, numpy as np
from conftest import N, DATA, osoba, akce
from popisky import server, sprava as S, kontrola as K
from popisky.databaze import uloz_vyrez, nacti_naucene, uloz_naucene, vyrezy_osoby
from popisky.tvare import TvarovyModel
from popisky.zpracovani import Popisovac


def _nauc(jmeno, kolik=1):
    m = TvarovyModel(); img = cv2.imread(str(DATA / "two_people.jpg"))
    tv = m.najdi(img, s_vyrezem=True)[:kolik]
    k = N.normalizuj(jmeno); g = nacti_naucene()
    g[k] = {"jmeno": jmeno, "plus": [t["emb"] for t in tv], "minus": []}
    for t in tv:
        uloz_vyrez(k, "plus", t["vyrez"])
    uloz_naucene(g)
    return k


def _o(jmeno):
    return next(o for o in S.prehled()["osoby"] if o["jmeno"] == jmeno)


def test_naucena_tvar_jako_nahled_a_smazani():
    S.uloz_osobu(None, {"jmeno": "Jakub Zbořil", "skupina": "Hokej"})
    k = _nauc("Jakub Zbořil", 2)
    o = _o("Jakub Zbořil")
    assert o["foto"] == "" and o["vyrez"] and o["nauceno"] == 2           # bez fotky tváře → náhled z naučené
    vid = [f.stem for f in vyrezy_osoby(k, "plus")]
    S.zapomen_vyrez("Jakub Zbořil", "plus", vid[0])
    assert _o("Jakub Zbořil")["nauceno"] == 1 and len(nacti_naucene()[k]["plus"]) == 1
    S.zapomen_vyrez("Jakub Zbořil", "plus", vid[1])
    o = _o("Jakub Zbořil")
    assert o["nauceno"] == 0 and o["vyrez"] == "" and k not in nacti_naucene()   # žádný „neviditelný“ otisk nezůstal


def test_titulni_fotka():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    k = _nauc("Barack Obama", 1)
    o = _o("Barack Obama"); prvni = o["foto"]; assert prvni
    from popisky.databaze import Databaze
    vsechny = [os.path.basename(str(p)) for p in Databaze().osoby[k].reference]
    druha = [f for f in vsechny if f != prvni][0]
    assert S.nastav_titulni("Barack Obama", soubor=druha)["foto"] == druha and _o("Barack Obama")["foto"] == druha
    vid = vyrezy_osoby(k, "plus")[0].stem
    r = S.nastav_titulni("Barack Obama", vyrez=vid)
    assert r == {"foto": "", "vyrez": vid} and _o("Barack Obama")["vyrez"] == vid
    S.zapomen_vyrez("Barack Obama", "plus", vid)                         # smazaná titulní → zpět na první fotku
    assert _o("Barack Obama")["foto"] == prvni


def test_srovnani_pri_startu():
    S.uloz_osobu(None, {"jmeno": "Jakub Zbořil", "skupina": "Hokej"})
    k = _nauc("Jakub Zbořil", 1)
    for f in vyrezy_osoby(k, "plus"):                                     # starší verze: výřez smazán, otisk zůstal
        f.unlink()
    assert len(nacti_naucene()[k]["plus"]) == 1
    assert k in S.srovnej_naucene()
    assert k not in nacti_naucene() and _o("Jakub Zbořil")["nauceno"] == 0


def test_neni_on_si_program_zapamatuje():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "a.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    zid = p.zpracuj(N.VSTUP / "a.jpg", znovu=True)["id"]; p.zavri()
    i = next(s["i"] for s in K.detail(zid)["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(zid, [{"i": i, "co": "odebrat"}])
    k = N.normalizuj("Barack Obama")
    assert len(nacti_naucene()[k]["minus"]) == 1 and len(vyrezy_osoby(k, "minus")) == 1
    assert next(s for s in K.detail(zid)["subjekty"] if s["i"] == i)["osoba"] == ""
    # ignorovat = správně, ale nedůležitý → žádné „tohle není on“
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "b.jpg")
    img = cv2.imread(str(N.VSTUP / "b.jpg")); cv2.imwrite(str(N.VSTUP / "b.jpg"), cv2.convertScaleAbs(img, alpha=1, beta=5))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    zid2 = p.zpracuj(N.VSTUP / "b.jpg", znovu=True)["id"]; p.zavri()
    j = next(s["i"] for s in K.detail(zid2)["subjekty"] if s["osoba"] == "Joe Biden")
    K.uloz(zid2, [{"i": j, "co": "ignorovat"}])
    assert not (nacti_naucene().get(N.normalizuj("Joe Biden")) or {}).get("minus")


def test_galerie_ui():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Jakub Zbořil", "skupina": "Hokej"}); k = _nauc("Jakub Zbořil", 1)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1440, "height": 950}); ch = []
            pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            pg.evaluate("try{localStorage.removeItem('dbPohled')}catch(e){}; DB_POHLED='mrizka'")
            pg.click("nav a[data-p=db]"); pg.wait_for_timeout(1000)
            karta = ".gk[data-j='Jakub Zbořil']"
            assert pg.locator(karta + " img").count() == 1 and "naučeno 1" in pg.inner_text(karta)
            assert pg.locator("#dbOsoby input").count() == 0                       # v kartách žádné pole (AutoFill)
            assert pg.evaluate("(()=>{const e=new MouseEvent('contextmenu',{bubbles:true,cancelable:true}); document.querySelector('.gk').dispatchEvent(e); return e.defaultPrevented})()")
            pg.click(karta + " .gk-i"); pg.wait_for_timeout(1200)
            assert pg.is_visible("#ePortret") and "naučeno 1" in pg.inner_text("#eStav")
            pg.hover("#eNauc > div.plus"); pg.click("#eNauc > div.plus .x"); pg.wait_for_timeout(1500)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(800)                   # zavřeno Esc – přehled stejně sedí
            assert "naučeno" not in pg.inner_text(karta) and "bez fotky" in pg.inner_text(karta)
            # titulní fotka z okna osoby
            pg.click(".gk[data-j='Barack Obama'] .gk-i"); pg.wait_for_timeout(1200)
            assert pg.locator("#eFotky > div.tit-on").count() == 1
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()
