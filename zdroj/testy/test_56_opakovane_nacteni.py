"""2.0.14: Načíst → Kontrola → Popsat → znovu Načíst. Už popsané fotky se nesmí rozpoznávat znovu
(záznam by se přepsal na nezapsaný, opravy z Kontroly by zmizely a další Popsat by je přepsal)."""
import cv2, pytest
from conftest import N, DATA, osoba, akce, meta
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac


def _beh(a, nanecisto, znovu=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(f, znovu=znovu, nanecisto=nanecisto) for f in sorted(N.VSTUP.glob("*.jpg"))]
    finally:
        p.zavri()


def test_znovu_nacist_nezahodi_opravy():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="Jednání. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    img = cv2.imread(str(DATA / "two_people.jpg"))
    for k in range(3):
        cv2.imwrite(str(N.VSTUP / f"f{k}.jpg"), cv2.convertScaleAbs(img, alpha=1.0, beta=10 * k))
    v = _beh(a, nanecisto=True)                                     # 1) Načíst
    assert all(x["kontrola"] and x["nacteno"] for x in v)
    for x in v:                                                     # 2) Kontrola: neznámý je Joe Biden
        det = K.detail(x["id"])
        nez = next(s for s in det["subjekty"] if s["hlavni"] and not s.get("osoba"))
        K.uloz(x["id"], [{"i": nez["i"], "co": "nova" if x is v[0] else "osoba", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    _beh(a, nanecisto=False)                                        # 3) Popsat
    for f in N.VSTUP.glob("*.jpg"):
        assert meta(f)["osoby"] == ["Barack Obama", "Joe Biden"]
    assert all(r is None for r in _beh(a, nanecisto=True))          # 4) znovu Načíst: hotové fotky se přeskočí
    for x in v:
        z = K.nacti(x["id"])
        assert not z.get("nanecisto") and not z["kontrola"]          # záznam zůstal zapsaný a opravený
    _beh(a, nanecisto=False)                                        # 5) a další Popsat nic nepokazí
    for f in N.VSTUP.glob("*.jpg"):
        assert meta(f)["osoby"] == ["Barack Obama", "Joe Biden"]
        assert meta(f)["popisek"] == "Jednání. Na snímku (zleva) Barack Obama a Joe Biden."
    # vědomě znovu (přepínač „Popsat i fotky, které už program jednou popsal“) – rozpozná znovu, Biden už je naučený
    v2 = _beh(a, nanecisto=True, znovu=True)
    assert all(x and x["jmena"] == ["Barack Obama", "Joe Biden"] for x in v2)


def test_vysledek_dvakrat_je_jedna_karta():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            n = pg.evaluate("""()=>{const v={soubor:"a.jpg",cesta:"/x/a.jpg",id:"1",jmena:[],kontrola:["neznámá osoba"],nacteno:true};
              pridejVysledek(v); pridejVysledek(v); pridejVysledek({...v,kontrola:[]});
              return [document.querySelectorAll('#res .it').length, ok, kon]}""")
            assert n == [1, 1, 0]
            b.close()
    finally:
        srv.shutdown()


def test_znovu_nacist_s_kopiemi_do_hotovo():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    cv2.imwrite(str(N.VSTUP / "f.jpg"), cv2.imread(str(DATA / "two_people.jpg")))

    def beh(nanecisto):
        p = Popisovac(a, hlaseni=lambda *_: None, na_miste=False)
        try:
            return p.zpracuj(N.VSTUP / "f.jpg", nanecisto=nanecisto)
        finally:
            p.zavri()
    v = beh(True)
    det = K.detail(v["id"]); nez = next(s for s in det["subjekty"] if s["hlavni"] and not s.get("osoba"))
    K.uloz(v["id"], [{"i": nez["i"], "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    beh(False)
    assert beh(True) is None and not K.nacti(v["id"]).get("nanecisto")
    assert meta(N.HOTOVO / "Senát" / "f.jpg")["osoby"] == ["Barack Obama", "Joe Biden"]


def test_pocet_nove_naucenych_lidi():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    akce("Senát", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["vše"])
    cv2.imwrite(str(N.VSTUP / "f.jpg"), cv2.imread(str(DATA / "two_people.jpg")))
    server.ULOHA.reset(); server.ULOHA.bezi = True
    server._popis_bez("Senát", N.VSTUP, False, False, na_miste=True, nanecisto=True)
    st = server.ULOHA.stav()
    assert st["nauceno"]["tvari"] == 3 and sorted(st["nauceno"]["osoby"]) == ["Barack Obama", "Joe Biden"]
    assert any("Naučeno 3 nových tváří u 2 lidí" in l["text"] for l in st["log"])
    server.ULOHA.reset(); server.ULOHA.bezi = True                      # podruhé už nic nového
    server._popis_bez("Senát", N.VSTUP, True, False, na_miste=True, nanecisto=True)
    assert server.ULOHA.stav()["nauceno"]["tvari"] == 0
