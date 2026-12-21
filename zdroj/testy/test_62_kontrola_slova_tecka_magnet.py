"""2.4.1: tečka na konci popisku, klíčová slova v Kontrole (aktuální po ignorování, úpravy fotografem),
Kontrola sama nepřeskakuje na další fotku, slabé nálezy (zátylek, logo) nedostanou jméno tak snadno."""
import shutil
from pathlib import Path
import cv2, numpy as np, pytest
from conftest import N, DATA, osoba, akce, meta
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac, vypln_popisek


def test_tecka_na_konci_popisku():
    S, n = "Zápas, %DATUM%, %MESTO%. %JMENA%", {"%DATUM%": "17. prosince", "%MESTO%": "Ostrava"}
    assert vypln_popisek(S, "trenér Miloš Holaň", n) == "Zápas, 17. prosince, Ostrava. trenér Miloš Holaň."
    assert vypln_popisek(S, "", n) == "Zápas, 17. prosince, Ostrava."
    assert vypln_popisek(S + ".", "", n) == "Zápas, 17. prosince, Ostrava."            # ne dvě tečky
    assert vypln_popisek(S + ".", "A a B", n) == "Zápas, 17. prosince, Ostrava. A a B."
    assert vypln_popisek("Akce. [[Na snímku %JMENA%]]", "A", {}) == "Akce. Na snímku A."
    assert vypln_popisek("Akce. [[Na snímku %JMENA%]]", "", {}) == "Akce."
    assert vypln_popisek("Čekání...", "", {}) == "Čekání..."                            # tři tečky zůstanou
    assert vypln_popisek("%JMENA%!", "A", {}) == "A!"
    assert vypln_popisek("%JMENA% slaví.", "A", {}) == "A slaví."                         # jména uprostřed: beze změny


def _foto_dvou(a, jmeno="a.jpg"):
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / jmeno)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return p, p.zpracuj(N.VSTUP / jmeno, znovu=True, nanecisto=True)["id"]
    finally:
        p.zavri()


def test_klicova_slova_po_ignorovani_a_upravy():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"], klicova_slova=["politika", "senát"])
    _, zid = _foto_dvou(a)
    d = K.detail(zid)
    assert {"politika", "senát", "Barack Obama", "Joe Biden"} <= set(d["slova"])
    i = next(s["i"] for s in d["subjekty"] if s["osoba"] == "Joe Biden")
    K.uloz(zid, [{"i": i, "co": "ignorovat"}])
    assert "Joe Biden" not in K.detail(zid)["slova"]                     # ignorovaný už v klíčových slovech není
    assert "Joe Biden" not in K.nacti(zid)["slova"]
    # fotograf přidá vlastní slovo a jedno z popisku odebere
    d = K.uloz_slova(zid, [x for x in K.detail(zid)["slova"] if x != "senát"] + ["Washington"])
    assert "Washington" in d["slova"] and "senát" not in d["slova"]
    # „Popsat fotky“ zapíše do fotky přesně to
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "a.jpg", nanecisto=False)
    finally:
        p.zavri()
    sl = meta(N.VSTUP / "a.jpg")["klicova_slova"]
    assert "Washington" in sl and "senát" not in sl and "politika" in sl and "Joe Biden" not in sl and "Barack Obama" in sl
    # u zapsané fotky se změna projeví ve fotce hned
    K.uloz_slova(zid, K.detail(zid)["slova"] + ["Kapitol"])
    assert "Kapitol" in meta(N.VSTUP / "a.jpg")["klicova_slova"]
    K.uloz_slova(zid, [x for x in K.detail(zid)["slova"] if x != "Kapitol"])
    assert "Kapitol" not in meta(N.VSTUP / "a.jpg")["klicova_slova"]


def test_slaby_nalez_prisneji():
    a = akce("Senát", popisek="%JMENA%", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        silny = {"box": (0, 0, 200, 200), "skore": 0.93}
        slaby = {"box": (0, 0, 200, 200), "skore": 0.72}
        assert p._prisneji(slaby, False) >= p._prisneji(silny, False) + 0.1
        assert p.model.je_sum(np.ones(128, np.float32)) is False        # SFace: test šumu se nepoužívá
    finally:
        p.zavri()


EF = Path("/home/claude/modely_vydani/edgeface-base")


@pytest.mark.skipif(not (EF / "edgeface_base.onnx").exists(), reason="EdgeFace není k dispozici")
def test_edgeface_sum_odliseny_od_tvari():
    import json
    from popisky import modely as M
    from popisky.tvare import TvarovyModel
    tm = TvarovyModel()
    m = json.loads((EF / "model.json").read_text()); m["slozka"] = str(EF)
    tm.rozpoznavac = M.Rozpoznavac(m)
    tm._sum = None
    assert tm.je_sum(tm.rozpoznavac.otisk(np.full((112, 112, 3), 128, np.uint8)))
    for f in ("obama.jpg", "biden.jpg", "two_people.jpg"):
        img = cv2.imread(str(DATA / f))
        for c in tm._sluc(tm._detekce(img, 1600), 0.85):
            assert not tm.je_sum(tm.rozpoznavac.otisk(M.zarovnej(img, c))), f


def test_kontrola_neprepina_sama_a_panel_slov():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"], klicova_slova=["politika"])
    ids = []
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    img = cv2.imread(str(DATA / "two_people.jpg"))
    for k, n in enumerate(("a.jpg", "b.jpg")):          # stejné fotky by sdílely jeden záznam
        cv2.imwrite(str(N.VSTUP / n), cv2.convertScaleAbs(img, alpha=1.0, beta=6 * k))
        ids.append(p.zpracuj(N.VSTUP / n, znovu=True)["id"])
    p.zavri()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950})
            ch = []; pg.on("pageerror", lambda e: ch.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
            pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(500)
            pg.evaluate(f"()=>{{kOtevri('{ids[0]}')}}"); pg.wait_for_timeout(900)
            assert "politika" in pg.inner_text("#kSlova") and "Barack Obama" in pg.inner_text("#kSlova")
            # zbylou neznámou tvář ignorovat → vše určeno, ale fotka zůstane otevřená
            d = K.detail(ids[0]); i = next(s["i"] for s in d["subjekty"] if s["hlavni"] and not s["osoba"])
            pg.evaluate(f"kUloz([{{i:{i},co:'ignorovat'}}])"); pg.wait_for_timeout(2000)
            assert pg.evaluate("()=>KDET.id") == ids[0]
            # klíčové slovo přidat přes Enter a odebrat křížkem – zapíše se do fotky hned
            pg.fill("#kSlovoNove", "Washington"); pg.press("#kSlovoNove", "Enter"); pg.wait_for_timeout(1200)
            assert "Washington" in meta(N.VSTUP / "a.jpg")["klicova_slova"]
            assert pg.evaluate("()=>KDET.id") == ids[0]                  # Enter v poli nepřepnul fotku
            pg.click("#kSlova .k-slovo:has-text('Washington') button"); pg.wait_for_timeout(1200)
            assert "Washington" not in meta(N.VSTUP / "a.jpg")["klicova_slova"]
            pg.keyboard.press("Enter"); pg.wait_for_timeout(1500)        # až Enter = další fotka
            assert pg.evaluate("()=>KDET.id") == ids[1]
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()
