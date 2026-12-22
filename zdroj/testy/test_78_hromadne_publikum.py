"""2.6.3 – hromadné označení fotek jako publikum (výběr tažením myší) a hlediště v perspektivě = publikum."""
from conftest import N, DATA, osoba, akce
from popisky import server, kontrola as K
from popisky.zpracovani import Popisovac
from popisky.metadata import ExifTool


def test_hlediste_v_perspektive_je_publikum():
    P = Popisovac
    assert P.je_publikum([81] * 30 + [87, 89, 90, 90, 91, 103])               # tribuna zepředu
    assert not P.je_publikum([81] * 25 + [86, 87, 90, 91, 103, 283])          # hráč před tribunou
    assert not P.je_publikum([60] * 25 + [200, 210, 190])                     # tři řečníci před sálem
    rady, w = [], 220.0
    for _ in range(8):                                                       # sál: vpředu velké tváře, vzadu malé
        rady += [w * k for k in (0.92, 0.97, 1.0, 1.03, 1.06, 1.1)]
        w *= 0.75
    assert P.je_publikum(rady)


def test_hromadne_publikum_tazenim_mysi():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    N.nastav_hodnotu("PUBLIKUM_OD", "0")                    # vypnuto -> fotky s davem skončí v Kontrole
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Sal", popisek="Akce. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    ids = []
    import cv2
    for i, f in enumerate(["hokej_fanousci.jpg", "hokej_fanousci.jpg", "two_people.jpg"]):
        img = cv2.imread(str(DATA / f))
        cv2.imwrite(str(N.VSTUP / f"s{i}.jpg"), cv2.flip(img, 1) if i == 1 else img)   # jiné pixely = jiná fotka
        ids.append(p.zpracuj(N.VSTUP / f"s{i}.jpg", znovu=True)["id"])
    p.zavri()
    assert all(K.ke_kontrole(K.nacti(i)) for i in ids)
    N.nastav_hodnotu("PUBLIKUM_OD", "20")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1400, "height": 560})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(1200)
            its = pg.query_selector_all("#kFotky .it")
            assert len(its) == 3
            assert not pg.is_visible("#kVyberLista")
            # ⌘-klik vybere jednu fotku (neotevře ji), druhý ⌘-klik ji odznačí
            its[0].click(modifiers=["Meta"]); assert pg.evaluate("KVYBER.size") == 1 and pg.is_visible("#kVyberLista")
            assert pg.is_hidden("#kDetail")
            its[0].click(modifiers=["Meta"]); assert pg.evaluate("KVYBER.size") == 0
            # laso přes všechny tři fotky
            r0, r2 = its[0].bounding_box(), its[2].bounding_box()
            # začne se vlevo vedle první fotky (mimo ni) – i tak ji vybere
            x0, y0 = r0["x"] - 12, r0["y"] + 70
            pg.mouse.move(x0, y0); pg.mouse.down()
            pg.mouse.move((r0["x"] + r2["x"]) / 2, r0["y"] + 60, steps=5)
            x1, y1 = r2["x"] + 40, r2["y"] + 80
            pg.mouse.move(x1, y1, steps=5)
            # obdélník lasa je přesně tam, kde je myš (dřív ho panel s rozmazaným pozadím posouval)
            lb = pg.eval_on_selector("#kLaso", "e=>{const r=e.getBoundingClientRect(); return [r.left,r.top,r.right,r.bottom]}")
            ocek = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
            assert all(abs(a - b) <= 2 for a, b in zip(lb, ocek)), (lb, ocek)
            # posun seznamu kolečkem během tažení: začátek lasa zůstane u fotky, kde začal
            sc = pg.evaluate("(()=>{const m=document.querySelector('main'); return m.scrollHeight-m.clientHeight})()")
            if sc > 30:
                pg.evaluate("document.querySelector('main').scrollTop+=30"); pg.mouse.move(x1, y1 + 1)
                lb2 = pg.eval_on_selector("#kLaso", "e=>e.getBoundingClientRect().top")
                assert abs(lb2 - (y0 - 30)) <= 2, (lb2, y0)
            pg.mouse.up()
            pg.wait_for_timeout(200)
            assert pg.evaluate("KVYBER.size") == 3, pg.evaluate("[...KVYBER]")
            assert pg.is_hidden("#kDetail")                      # tažení fotku neotevře
            assert len(pg.query_selector_all("#kFotky .it.sel")) == 3
            pg.click("#kVyberPub"); pg.wait_for_timeout(300)
            pg.click("#dlg .btn.pri"); pg.wait_for_timeout(500)
            K.pockej_na_hromadne(); pg.wait_for_timeout(1500)
            assert pg.evaluate("KVYBER.size") == 0
            b.close()
    finally:
        srv.shutdown()
    et = ExifTool()
    try:
        for i in ids:
            z = K.nacti(i)
            assert z["publikum"] and not K.ke_kontrole(z), z.get("kontrola")
            meta = et.precti(K.cesta_fotky(z))
            slova = meta.get("Keywords") or meta.get("IPTC:Keywords") or []
            slova = [slova] if isinstance(slova, str) else slova
            assert N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"] not in slova
    finally:
        et.zavri()
    # jistě poznaný člověk zůstane v popisku
    assert "Barack Obama" in K.vysledek_ze_zaznamu(K.nacti(ids[2]))["jmena"]
    assert K.vysledek_ze_zaznamu(K.nacti(ids[2]))["publikum"]


def test_rozpoznavac_otevrene_fotky_se_pouzije_znovu_a_obnovi_po_zmene():
    """Otevření fotky v Kontrole nestaví rozpoznávač pokaždé znovu – ale po změně databáze ano."""
    import cv2
    from popisky.tvare import TvarovyModel
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Sal2", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    cv2.imwrite(str(N.VSTUP / "t.jpg"), cv2.imread(str(DATA / "two_people.jpg")))
    z = K.nacti(p.zpracuj(N.VSTUP / "t.jpg", znovu=True)["id"]); p.zavri()
    r1 = K._rozpoznavac(z, Popisovac, TvarovyModel)
    assert K._rozpoznavac(z, Popisovac, TvarovyModel) is r1
    assert "barack obama" in {k.lower().replace("_", " ") for k in r1.galerie} or r1.galerie
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    r2 = K._rozpoznavac(z, Popisovac, TvarovyModel)
    assert r2 is not r1 and len(r2.galerie) == len(r1.galerie) + 1
    assert r2.model is r1.model                         # model se znovu nenačítá
    # Kontrola teď Bidena na otevřené fotce pozná
    assert K.prehodnot(z["id"])
    assert len(K.vysledek_ze_zaznamu(K.nacti(z["id"]))["jmena"]) == 2


def test_odebrani_na_pozadi_a_bez_zbytecneho_zapisu():
    """2.6.5 – odebrání z Kontroly: fotky zmizí ze seznamu hned, zápis běží na pozadí; do fotek
    „V pořádku“ (bez štítku KONTROLA) se vůbec nezapisuje (NAS); rozdělaná práce se dokončí po restartu."""
    import cv2, time
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Sal3", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    ids = []
    for i, f in enumerate(["obama.jpg", "two_people.jpg", "biden.jpg"]):
        cv2.imwrite(str(N.VSTUP / f"o{i}.jpg"), cv2.imread(str(DATA / f)))
        ids.append(p.zpracuj(N.VSTUP / f"o{i}.jpg", znovu=True)["id"])
    p.zavri()
    ok = [i for i in ids if not K.ke_kontrole(K.nacti(i))]
    kon = [i for i in ids if K.ke_kontrole(K.nacti(i))]
    assert ok and kon
    cesty = {i: K.cesta_fotky(K.nacti(i)) for i in ids}
    mt = {i: cesty[i].stat().st_mtime_ns for i in ids}
    # odebrání naplánované: v seznamu ani v detailu hned nejsou
    K._naplanuj(ids, "odebrat")
    assert not [x for x in K.seznam() if x["id"] in ids]
    try:
        K.nacti(ids[0]); assert False
    except K.ChybaKontroly:
        pass
    # „restart“: rozdělanou práci dokončí spuštění na pozadí
    K.spust_hromadne(); K.pockej_na_hromadne()
    assert not any(K._zaznam_cesta(i).exists() for i in ids)
    assert all(cesty[i].stat().st_mtime_ns == mt[i] for i in ok)      # fotky bez štítku: žádný zápis
    slovo = N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"]
    et = ExifTool()
    try:
        for i in ids:
            m = et.precti(cesty[i]); sl = m.get("Keywords") or []
            sl = [sl] if isinstance(sl, str) else sl
            assert slovo not in sl, (i, sl)
    finally:
        et.zavri()
    assert K.HROMADNE["bezi"] is False and K.HROMADNE["hotovo"] == len(ids)
