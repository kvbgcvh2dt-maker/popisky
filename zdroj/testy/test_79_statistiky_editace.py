"""2.7.0 – Statistiky (úspěšnost, lidé, akce, tým) a Editace databáze (záložky, kvalita dat)."""
import copy
import cv2
from conftest import N, DATA, osoba, akce
from popisky import server, synchronizace as S, sprava as SPV, statistiky as ST, kontrola as K, kvalita as KV, rozbor as RZ
from popisky.zpracovani import Popisovac
import test_30_prehledy_vykon as T30


def _popis(nazev, fotky, flip=False):
    a = akce(nazev, popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    ids = []
    for i, f in enumerate(fotky):
        img = cv2.imread(str(DATA / f))
        cv2.imwrite(str(N.VSTUP / f"{nazev[:3]}{i}.jpg"), cv2.flip(img, 1) if flip else img)
        ids.append(p.zpracuj(N.VSTUP / f"{nazev[:3]}{i}.jpg", znovu=True)["id"])
    p.zavri()
    return ids


def test_pocitadla_uspesnosti_a_omyly():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    ids = _popis("Sal", ["obama.jpg", "two_people.jpg"])
    ST.uloz_ted()
    c = ST.nacti()["celkem"]
    assert c["fotek_popsano"] == 2 and c["tvari_poznano"] >= 2
    # program napsal Obamu – fotograf v Kontrole řekne, že je to Biden → omyl u Obamy
    z = K.nacti(ids[0])
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("osoba") == "barack obama")
    K.uloz(ids[0], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    d = ST.nacti()
    assert d["celkem"].get("omylu") == 1
    assert d["omyly_osob"]["barack obama"]["n"] == 1
    # potvrzení vlastního (ručního) určení už není omyl
    K.uloz(ids[0], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert ST.nacti()["celkem"].get("omylu") == 1
    # „Není to on“ u jména, které napsal program = omyl
    z = K.nacti(ids[1])
    j = next((i for i, s in enumerate(z["subjekty"]) if s.get("osoba") and not s.get("rucne")), None)
    if j is not None:
        K.uloz(ids[1], [{"i": j, "co": "odebrat"}])
        assert ST.nacti()["celkem"].get("omylu") == 2
    # sdílené statistiky nesou nová počitadla, ale ne jména (omyly osob zůstávají místně)
    sh = ST.souhrn_pro_sdileni("Já")
    assert "omylu" in sh["celkem"] and "omyly_osob" not in sh
    assert "omylu" in ST._cisty_blok(sh["celkem"])


def test_rozbor_lide_akce_slabe():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", DATA / "biden.jpg", DATA / "biden.jpg")
    _popis("Zastupitelstvo", ["obama.jpg", "two_people.jpg", "biden.jpg"])
    _popis("Hokej", ["obama.jpg"], flip=True)
    ST.zapis_omyl("barack obama")
    r = RZ.rozbor()
    for o in ("tyden", "mesic", "celkem"):
        assert r[o]["lide"][0]["jmeno"] == "Barack Obama" and r[o]["lide"][0]["fotek"] == 3
        akce_ = {a["akce"]: a for a in r[o]["akce"]}
        assert akce_["Zastupitelstvo"]["fotek"] == 3 and akce_["Hokej"]["fotek"] == 1
    assert r["plete"] == [{"jmeno": "Barack Obama", "omylu": 1, "posledni": r["plete"][0]["posledni"]}]
    slabi = [x["jmeno"] for x in r["slabe"]]
    assert "Barack Obama" in slabi and "Joe Biden" not in slabi          # Biden má 3 fotky


def test_kvalita_databaze():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    SPV.vytvor_klub("HC Test", "Hokej")
    for d in [{"jmeno": "Neymar", "skupina": "Fotbal"}, {"jmeno": "Petr Hrac", "skupina": "Hokej", "klub": "HC Test", "cislo": "17"},
              {"jmeno": "Pavel Hrac", "skupina": "Hokej", "klub": "HC Test", "cislo": "18"}, {"jmeno": "Ondra Bezklubu", "skupina": "Hokej"}]:
        SPV.uloz_osobu(None, d)
    # stejné číslo vznikne např. sloučením databází kolegů (ruční uložení ho nedovolí)
    from popisky.databaze import SOUPISKY
    f = SOUPISKY / "HC Test.csv"
    t = f.read_text(encoding="utf-8")
    assert "18" in t
    f.write_text(t.replace("18", "17"), encoding="utf-8")
    r = KV.kontrola()
    typy = {(x["typ"], x["jmeno"]) for x in r["nalezy"]}
    assert ("jmeno", "Neymar") in typy and ("bez_fotky", "Neymar") in typy
    assert ("stejne_cislo", "Pavel Hrac · Petr Hrac") in typy
    assert ("bez_klubu", "Ondra Bezklubu") in typy
    assert not any(x["jmeno"] == "Joe Biden" for x in r["nalezy"])
    k = next(x["klic"] for x in r["nalezy"] if x["typ"] == "jmeno")
    KV.v_poradku(k)
    r2 = KV.kontrola()
    assert ("jmeno", "Neymar") not in {(x["typ"], x["jmeno"]) for x in r2["nalezy"]} and r2["skryto"] == 1
    assert r["nalezy"][0]["vaha"] >= r["nalezy"][-1]["vaha"]


def test_stranky_statistiky_a_editace(monkeypatch):
    from playwright.sync_api import sync_playwright
    T30._falesny_github(monkeypatch, copy.deepcopy(T30.OBSAH)); S.prehled_repa()
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    from popisky import spravci as SP
    monkeypatch.setattr(SP, "jsem_spravce", lambda: True)
    for k, v in [("SPRAVCE_OZNAMENO", "ano"), ("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"),
                 ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    SPV.uloz_osobu(None, {"jmeno": "Neymar", "skupina": "Fotbal"})
    _popis("Sal", ["obama.jpg"])
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(900)
            pg.click('nav a[data-p="statistiky"]'); pg.wait_for_timeout(1500)
            assert "%" in pg.inner_text("#stUsp")                       # 1 fotka bez Kontroly → 100 %
            assert "Barack Obama" in pg.inner_text("#stLide") and "Sal" in pg.inner_text("#stAkce")
            assert "Eva" in pg.inner_text("#stUziv") and pg.query_selector("#stUziv svg.spark")
            pg.click('#stLideTab a[data-l="slabe"]'); pg.wait_for_timeout(200)
            assert "Neymar" in pg.inner_text("#stLide")
            for o in ("mesic", "celkem"):
                pg.click(f'#stObdobi a[data-o="{o}"]'); pg.wait_for_timeout(150)
            # Editace: záložky, kvalita s počtem, přechod na osobu v Databázi
            pg.click('nav a[data-p="editace"]'); pg.wait_for_timeout(1500)
            assert pg.is_visible("#kartaKvalita") and "Neymar" in pg.inner_text("#kvSeznam")
            assert pg.is_visible("#edN_ukoly")
            for tb, karta in [("osoby", "#soSeznam"), ("kolegove", "#spSpravci"), ("historie", "#spHist"), ("nastroje", "#drBtn")]:
                pg.click(f'#edTaby a[data-e="{tb}"]'); pg.wait_for_timeout(200)
                assert pg.is_visible(karta) and not pg.is_visible("#kartaKvalita"), tb
            pg.click('#edTaby a[data-e="ukoly"]'); pg.wait_for_timeout(200)
            pg.click("#kvSeznam .kv-r .btn:not(.ghost)"); pg.wait_for_timeout(900)
            assert pg.evaluate("document.querySelector('nav a.on').dataset.p") == "db" and pg.input_value("#fHledat")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_kvalita_stejny_kod_pm():
    from popisky.kody import import_kodu
    SPV.vytvor_klub("HC Kody", "Hokej"); SPV.vytvor_klub("HC Jine Kody", "Hokej")
    # dva kluby se stejným písmenem kódu: K12 u dvou různých hráčů
    import_kodu("K12\tJan Kodovy\tHC Kody\nK13\tKarel Kodovy\tHC Kody\n", "a.txt")
    import_kodu("K12\tPetr Kodovy\tHC Jine Kody\n", "b.txt")
    r = KV.kontrola()
    # 2.7.11: dva kluby jednoho sportu se stejným písmenem = jedna zpráva „stejná zkratka klubů“ (místo stejný kód u hráčů)
    assert any((x["typ"] == "stejny_kod" and x["detail"] == "K12") or (x["typ"] == "stejna_zkratka" and x["detail"] == "K")
               for x in r["nalezy"]), [x for x in r["nalezy"] if "Kod" in x["jmeno"]]
