"""Kontrola: „Předchozí fotka“ vrátí na fotku, kterou fotograf právě opustil – potvrzenou i přeskočenou."""
import cv2
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce, meta
from popisky import server
from popisky.zpracovani import Popisovac


@pytest.fixture(scope="module")
def adresa():
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_predchozi_fotka(adresa, prohlizec):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    fotky = {}
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    for i in range(4):
        f = N.VSTUP / f"F{i}.jpg"; img = cv2.imread(str(DATA / "two_people.jpg")); img[:12, :12 + 40 * i] = 0   # jiný obsah = jiný záznam
        cv2.imwrite(str(f), img)
        p.zpracuj(f); fotky[f.name] = f
    p.zavri()
    with sync_playwright() as pw:
        b = getattr(pw, prohlizec).launch(); pg = b.new_page(bypass_csp=True, viewport={"width": 1280, "height": 820})
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        kde = lambda: pg.inner_text("#kNazev").split(" · ")[0]
        def az(podminka):
            for _ in range(150):
                if podminka(): break
                pg.wait_for_timeout(100)
            else: raise AssertionError("nedočkal jsem se: " + kde())
            pg.wait_for_timeout(500)
        ceka = lambda jmeno: az(lambda: kde() == jmeno and pg.is_visible("#kDetail"))
        def jinam(akce_fn):
            z = kde(); akce_fn()
            az(lambda: kde() != z); return kde()
        pg.goto(adresa); pg.wait_for_timeout(800)
        pg.click("nav a[data-p=kontrola]"); az(lambda: pg.locator("#kFotky .it").count() == 4)
        pg.click("#kFotky .it"); pg.wait_for_selector("#kFoto .ram.p"); pg.wait_for_timeout(500)
        A = kde()
        assert pg.is_disabled("#kPred")                                    # první fotka: není kam zpět
        # potvrzená fotka -> zpět na ni a znovu vpřed tam, kde jsem byl
        B = jinam(lambda: pg.click("#kHotovoBtn"))
        assert pg.is_enabled("#kPred")
        assert jinam(lambda: pg.click("#kPred")) == A
        assert jinam(lambda: pg.click("#kDalsi")) == B
        # přeskočené: „Další“ neskáče mezi dvěma fotkami dokola, zpět vede stejnou cestou (i klávesami)
        C = jinam(lambda: pg.click("#kDalsi")); D = jinam(lambda: pg.keyboard.press("ArrowRight"))
        assert len({A, B, C, D}) == 4
        assert jinam(lambda: pg.keyboard.press("ArrowLeft")) == C
        assert jinam(lambda: pg.keyboard.press("ArrowLeft")) == B
        assert jinam(lambda: pg.keyboard.press("ArrowLeft")) == A
        assert pg.is_disabled("#kPred")
        # potvrzenou fotku jde po návratu opravit: ignorovaná tvář dostane jméno a zapíše se do souboru
        pg.click("#kFoto .ram.ig"); pg.wait_for_selector("#kHledat")
        pg.click("text=Nový člověk"); pg.fill("#nJm", "Joe Biden"); pg.fill("#nSk", "Politici"); pg.click("#kNovaUloz")
        az(lambda: "Joe Biden" in pg.inner_text("#kPopisek"))
        az(lambda: not pg.is_visible("#ovl"))
        from popisky import kontrola as K
        for _ in range(100):                                             # Joe Biden se doplní i na ostatních fotkách
            if not K.PREPOCET["bezi"]: break
            pg.wait_for_timeout(200)
        pg.wait_for_timeout(500)
        # nic dalšího ke kontrole -> seznam nabídne návrat k poslední fotce
        pg.keyboard.press("Enter"); pg.wait_for_selector("#kSeznam", state="visible"); pg.wait_for_selector("#kPosledni")
        pg.click("#kPosledni"); ceka(A)
        # Všechny: předchozí = o jednu zpět v pořadí seznamu
        pg.keyboard.press("Escape"); pg.wait_for_selector("#kSeznam", state="visible"); pg.click("#kFiltr a[data-f=vse]")
        az(lambda: pg.locator("#kFotky .it").count() == 4)
        jm = pg.locator("#kFotky .fn").all_inner_texts()
        pg.locator("#kFotky .it").nth(2).click(); ceka(jm[2])
        assert jinam(lambda: pg.click("#kPred")) == jm[1]
        assert jinam(lambda: pg.click("#kPred")) == jm[0]
        pg.wait_for_timeout(300); assert pg.is_disabled("#kPred")
        assert not chyby, chyby
        b.close()
    K.pockej_na_zapis()
    assert meta(fotky[A])["osoby"] == ["Barack Obama", "Joe Biden"]
