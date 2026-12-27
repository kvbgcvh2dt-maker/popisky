"""2.9.2: nástroje Správy v mobilu – Zdraví databáze, Kluby a soupisky, Podezřelé fotky tváří, záměny
a filtry Kvality. Data počítá Mac (nalezy_mobil.py), mobil posílá jen podepsané pokyny."""
import json, os, time
import numpy as np
import pytest
from conftest import N, DATA, osoba
from popisky import (synchronizace as Y, opravy as O, sprava as S, mobil as M, kvalita as KV, nalezy_mobil as NM,
                     podezrele as PZ, zameny as ZM, zdravi as ZD, pm)
from test_26_spravci_opravy import svet, _prepni, _sync   # noqa: F401
from test_33_mobilni_sprava import _do_repa, _navrh_z_mobilu, _parovani, _spravce
from test_34_mobil_stranka import web    # noqa: F401
from test_112_mobil_nalezy import _nalezy, _nahraj, _snimek, CESTA
from test_zz_audit10_m_stranka import XSS, _iphone, _odeslat, _otevri, _rozmery

FOTKY = "nalezy/fotky/Lukáš Kaboň.json"


@pytest.fixture(autouse=True)
def bez_provereni():
    PZ.STAV.update(bezi=False, nalezy=None, cas=0)
    yield
    Y.nastav_nesdilet([])
    PZ.STAV.update(bezi=False, nalezy=None, cas=0)


def _priprav():
    for k in ("HC Domácí", "HC Hosté", "HC Nový Hosté"):
        S.vytvor_klub(k, "Hokej")
    osoba("Adam Prvý", "Hokej", *[DATA / "obama.jpg"] * 3)
    osoba("Bedřich Druhý", "Hokej", DATA / "biden.jpg")
    osoba("Cyril Bezklubu", "Hokej", DATA / "obama2.jpg")
    osoba("Dan Tajný", "Hokej", DATA / "two_people.jpg")
    S._zapis_soupisku("HC Domácí", [("9", "Adam Prvý", ""), ("12", "Bedřich Druhý", ""), ("15", "Emil Bezfotky", ""), ("77", "Dan Tajný", "")])
    pm.uloz_zkratky({"HC Domácí": "H", "HC Hosté": "H"})
    ZM.zapis([{"spatne": N.normalizuj("Adam Prvý"), "spravne": N.normalizuj("Bedřich Druhý"), "zid": f"z{i}", "i": 0} for i in range(3)])


def _fotka(jmeno):
    return next(p for p in sorted(S._slozka_osoby(jmeno).iterdir()) if p.suffix.lower() in (".jpg", ".png"))


def _podezrele(*jmena):
    PZ.STAV.update(cas=time.time(), nalezy=[{"klic": f"foto|{N.normalizuj(j)}|{_fotka(j).name}", "typ": "foto", "jmeno": j, "skupina": "Hokej",
                   "klub": "HC Domácí", "soubor": _fotka(j).name, "id": "", "duvody": ["neshoda"], "vaha": 2, "podobnost": .1, "fotek": 3} for j in jmena])
    PZ._uloz_posledni()


def test_mac_posila_nastroje_bez_nesdilenych(svet):
    g = svet
    _spravce(g); _priprav(); _podezrele("Adam Prvý", "Dan Tajný")
    Y.nastav_nesdilet(["Dan Tajný"])
    M.propojit(); _sync()
    d = _nalezy(g)
    text = json.dumps(d, ensure_ascii=False)
    assert "Tajn" not in text and "tajn" not in text, text
    z = ZD.prehled()
    assert d["zdravi"]["skore"] == z["skore"] and [(x["typ"], x["pocet"]) for x in z["ukoly"]] == [(x["typ"], x["pocet"]) for x in d["zdravi"]["ukoly"]]
    k = {x["nazev"]: x for x in d["kluby"]}["HC Domácí"]
    assert (k["zkratka"], k["obsazeno"], k["hracu"]) == ("H", ["77"], 4) and ["Adam Prvý", "9", 3] in k["hraci"]
    assert d["zameny"] == [{"a": "Adam Prvý", "b": "Bedřich Druhý", "pocet": 3}] and len(d["dvojnici"]) == 1
    f = _nalezy(g, FOTKY)
    assert list(f) == [x["klic"] for x in d["foto"]["nalezy"]] and len(f) == 1
    import base64, cv2
    img = cv2.imdecode(np.frombuffer(base64.b64decode(next(iter(f.values()))), np.uint8), 1)
    assert max(img.shape) <= NM.STRANA_FOTKY
    _nahraj(g)
    assert _nahraj(g) == 0                                               # beze změny se nic nezapisuje
    PZ.STAV.update(nalezy=None, cas=0)                                   # nové spuštění programu: výsledek zůstane
    assert _nahraj(g) <= 1 and _nahraj(g) == 0 and FOTKY in g.soubory()     # nanejvýš se změní skóre (Mac ho bez prověření počítá bez fotek)
    assert _nalezy(g)["foto"]["stav"] == "hotovo"
    PZ.oznac_v_poradku(d["foto"]["nalezy"][0]["klic"])
    Y.nastav_nesdilet([]); PZ.oznac_v_poradku(f"foto|{N.normalizuj('Dan Tajný')}|{_fotka('Dan Tajný').name}")
    _sync()
    assert FOTKY not in g.soubory() and _nalezy(g)["foto"]["nalezy"] == []
    _podezrele("Adam Prvý"); PZ.vrat(d["foto"]["nalezy"][0]["klic"]); _podezrele("Adam Prvý"); _sync()
    assert FOTKY in g.soubory()
    M.odpojit(); _sync()
    assert not [x for x in g.soubory() if x.startswith("nalezy/")]


def test_pokyny_nastroju(svet, monkeypatch):
    g = svet
    _spravce(g); _priprav(); _podezrele("Adam Prvý")
    par = _parovani(M.propojit()["odkaz"]); _sync()
    _prepni("lukas", "petr"); _sync(); _prepni("petr", "lukas")
    foto = PZ.STAV["nalezy"][0]["klic"]; soubor = _fotka("Adam Prvý")
    spusteno = []
    monkeypatch.setattr(PZ, "spust", lambda: spusteno.append(1))
    pokyny = {"b01": {"akce": "hrac", "jmeno": "Cyril Bezklubu", "klub": "HC Domácí", "cislo": "33"},
              "b02": {"akce": "hrac", "jmeno": "Bedřich Druhý", "klub": "HC Domácí", "cislo": "21"},
              "b03": {"akce": "hrac", "jmeno": "Emil Bezfotky", "klub": "HC Domácí", "cislo": "9"},        # obsazené
              "b04": {"akce": "foto_smazat", "klic": foto}, "b05": {"akce": "foto_proverit"},
              "b06": {"akce": "zamena_skryt", "a": "Adam Prvý", "b": "Bedřich Druhý"},
              "b07": {"akce": "foto_smazat", "klic": "foto|adam prvý|../../../x.jpg"},
              "b08": {"akce": "hrac", "jmeno": "Nikdo Takový", "klub": "HC Domácí", "cislo": "44"}}
    for i, d in pokyny.items():
        assert NM.platny({"typ": "nalez", "data": d})
        _do_repa(g, f"navrhy/{i}.json", _navrh_z_mobilu(par, i, "nalez", d))
    for d in ({"akce": "hrac", "jmeno": "A", "klub": "B", "cislo": "x"}, {"akce": "hrac", "jmeno": "A", "klub": "B"}, {"akce": ["hrac"]},
              {"akce": "foto_smazat"}, {"akce": "zamena_skryt", "a": "x"}):
        assert not NM.platny({"typ": "nalez", "data": d}), d
    _sync()
    s = {j: c for c, j, _p in S._cti_soupisku("HC Domácí")}
    assert s == {"Adam Prvý": "9", "Cyril Bezklubu": "33", "Bedřich Druhý": "21", "Emil Bezfotky": "15", "Dan Tajný": "77"}
    assert not soubor.exists() and len(S._slozka_osoby("Adam Prvý").glob("*") and [p for p in S._slozka_osoby("Adam Prvý").iterdir() if p.suffix == ".jpg"]) == 2
    assert spusteno == [1] and ZM.nacti() == []
    d = _nalezy(g)
    assert set(d["chyby"]) == {"b03", "b07", "b08"} and "Adam Prvý" in d["chyby"]["b03"] and set(pokyny) <= set(d["vyrizene"])
    assert not [k for k in g.soubory() if k.startswith("navrhy/")]
    Y.nastav_nesdilet(["Adam Prvý"]); _sync()
    assert "Prvý" not in json.dumps(_nalezy(g)["chyby"], ensure_ascii=False)                                # ani v hlášce
    # kolega dostane číslo i smazání
    _prepni("lukas", "petr"); _sync()
    assert {j: c for c, j, _p in S._cti_soupisku("HC Domácí")}["Bedřich Druhý"] == "21"


def test_mobil_nastroje(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); _priprav(); osoba(XSS, "Politici", DATA / "biden.jpg"); _podezrele("Adam Prvý", "Bedřich Druhý")
    odkaz = M.propojit()["odkaz"]; _sync()
    chyby = []

    def sedi(pg):
        r = _rozmery(pg)
        assert not r["male"] and r["sirka"] <= 390 and (r.get("sheet") or 0) <= 390, r
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        t = pg.text_content("#zdravi")
        assert f"{ZD.prehled()['skore']} %" in t and "Možní dvojníci klubů" in t and "Podezřelé fotky tváří" in t
        sedi(pg); _snimek(pg, "m-prehled")
        # klepnutí na úkol otevře filtr Kvality
        pg.tap("[data-zd=stejna_zkratka]"); pg.wait_for_selector("#ktypy .on[data-k=stejna_zkratka]")
        assert pg.locator("#cast [data-i]").count() == 1
        sedi(pg); _snimek(pg, "m-kvalita")
        pg.locator("#cast [data-i]").tap(); pg.tap("#vKl"); pg.wait_for_selector("[data-zk]")
        pg.fill("[data-zk='1']", "1"); pg.tap("#zOk"); assert "jen písmena" in pg.text_content("#toast")
        pg.fill("[data-zk='1']", "HO"); sedi(pg); _odeslat(pg, "#zOk")
        assert "čeká na Mac" in pg.text_content("#cast [data-i]")
        pg.tap("#ktypy [data-k='*']")
        assert "Chybí funkce" in pg.text_content("#cast")
        # hráč bez klubu
        pg.tap("#ktypy [data-k=bez_klubu]"); pg.locator("#cast [data-i]", has_text="Cyril").tap(); pg.tap("#vKl"); pg.wait_for_selector("#dK")
        pg.tap("#dkOk"); assert "Vyber klub" in pg.text_content("#toast")
        pg.select_option("#dK", label="HC Domácí"); pg.fill("#dC", "9"); pg.tap("#dkOk"); assert "Adam Prvý" in pg.text_content("#toast")
        pg.fill("#dC", "33"); sedi(pg); _odeslat(pg, "#dkOk")
        # kluby
        pg.tap("#dilky [data-c=kluby]"); pg.wait_for_selector("#dvojnici")
        assert "bez fotky 1" in pg.locator("[data-kl='HC Domácí']").text_content()
        sedi(pg); _snimek(pg, "m-kluby", full_page=True)
        pg.tap("[data-kl='HC Domácí']"); pg.wait_for_selector("#kPr")
        assert "Emil Bezfotky" in pg.locator("#sheet [data-h]").first.text_content()
        sedi(pg); _snimek(pg, "m-klub")
        pg.locator("#sheet [data-h]", has_text="Bedřich").tap(); pg.wait_for_selector("#hC")
        pg.fill("#hC", "09"); pg.tap("#hOk"); assert "má v klubu už Adam Prvý" in pg.text_content("#toast")
        pg.fill("#hC", "21"); _odeslat(pg, "#hOk")
        pg.tap("[data-kl='HC Domácí']"); assert "čeká na Mac" in pg.locator("#sheet [data-h]", has_text="Bedřich").text_content()
        pg.tap("#kPr"); pg.fill("#kN", "HC Hosté"); pg.tap("#kNo"); assert "už je" in pg.text_content("#toast")
        pg.tap("#kNz"); pg.tap("#kZ")
        # dvojníci: hlavní tlačítko je bezpečné, sloučení se ptá znovu
        pg.locator("#dvojnici [data-dv]").tap(); pg.wait_for_selector("#dNe"); assert "pri" in pg.get_attribute("#dNe", "class")
        pg.tap("#dSl"); pg.wait_for_selector("#xOk"); assert "nejde vrátit" in pg.text_content("#sheet"); sedi(pg)
        pg.tap("#xZ"); _odeslat(pg, "#dNe")
        assert pg.locator("#dvojnici").count() == 0 and "Hosté" in pg.text_content("#dvojniciSkryte")
        # fotky tváří
        pg.tap("#dilky [data-c=foto]"); pg.wait_for_selector("#fotky img.foto")
        assert pg.locator("#fotky img").count() == 2 and pg.evaluate("[...document.querySelectorAll('#fotky img')].every(i=>i.src.startsWith('data:image/jpeg'))")
        assert pg.evaluate("Promise.all([...document.querySelectorAll('#fotky img')].map(i=>i.decode().then(()=>i.naturalWidth)))")[0] > 50
        sedi(pg); _snimek(pg, "m-fotky")
        pg.locator("[data-f]", has_text="Adam").tap(); pg.wait_for_selector("#fSm"); sedi(pg); _snimek(pg, "m-fotka")
        assert "pri" not in (pg.get_attribute("#fSm", "class") or "")
        _odeslat(pg, "#fSm")
        pg.locator("[data-f]", has_text="Bedřich").tap(); _odeslat(pg, "#fOk")
        assert pg.locator("[data-f]").count() == 0
        # záměny
        pg.tap("#dilky [data-c=zameny]"); pg.locator("[data-z]").tap(); pg.wait_for_selector("#zSk"); sedi(pg); _snimek(pg, "m-zamena")
        _odeslat(pg, "#zSk"); assert pg.locator("[data-z]").count() == 0
        # Mac pokyny provede
        zbyva = len(PZ.STAV["nalezy"]); assert zbyva == 2
        _sync()
        assert pm.nacti_zkratky()["HC Hosté"] == "HO" and not ZD.kluby()["dvojnici"] and PZ.posledni()["nalezy"] == [] and ZM.nacti() == []
        s = {j: c for c, j, _p in S._cti_soupisku("HC Domácí")}
        assert (s["Cyril Bezklubu"], s["Bedřich Druhý"]) == ("33", "21")
        pg.tap("nav button[data-v=historie]"); pg.tap("#obnov"); pg.wait_for_selector(".tag.g")
        karta = pg.locator("#obsah .card").first
        karta.locator(".tag.g").nth(6).wait_for()
        assert karta.locator(".tag.w").count() == 0 and karta.locator(".tag.b").count() == 0
        pg.tap("nav button[data-v=prehled]"); assert "Možní dvojníci" not in pg.text_content("#zdravi")
        assert pg.evaluate("window.__xss") is None
        # smazaná fotka jde z mobilu vrátit
        pred = len(list(S._slozka_osoby("Adam Prvý").glob("*.jpg")))
        pg.tap("nav button[data-v=historie]"); pg.locator("#obsah [data-v]", has_text="Smazání tváře u Adam").first.tap(); _odeslat(pg, "#rOk"); _sync()
        assert len(list(S._slozka_osoby("Adam Prvý").glob("*.jpg"))) == pred + 1
        b.close()
    assert not chyby, chyby


def test_starsi_mac_bez_nastroju(svet, web):
    """Mac, který nástroje ještě neposílá: Kontrola funguje jako dřív, díly ani Zdraví se neukážou."""
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); osoba("Kaka", "Politici", DATA / "obama.jpg")
    odkaz = M.propojit()["odkaz"]; _sync()
    d = {k: v for k, v in _nalezy(g).items() if k not in ("zdravi", "kluby", "dvojnici", "dvojnici_skryte", "zameny", "foto", "chyby", "dost")}
    obsah = json.dumps(d, ensure_ascii=False)
    _do_repa(g, CESTA, {"obsah": obsah, "hmac": M.podpis(obsah)})
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        assert pg.locator("#zdravi").count() == 0
        pg.tap("nav button[data-v=kontrola]"); pg.locator("[data-i]", has_text="Kaka").first.tap(); pg.wait_for_selector("#vOk")
        assert pg.locator("#dilky").count() == 0
        b.close()
    assert not chyby, chyby


def test_krizek_tip_a_hlaska(svet, web):
    """Tip „Přidat na plochu“ i tmavá hláška jdou zavřít křížkem; zavřený tip se už nevrátí."""
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); _priprav()
    odkaz = M.propojit()["odkaz"]; _sync()
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        pg.evaluate("()=>toast('Mobil je propojený s Popisky.')"); pg.wait_for_timeout(300)
        r = _rozmery(pg)
        assert not r["male"] and r["sirka"] <= 390, r
        for k in ("#toast .krizek", "#tipPlocha .krizek"):
            m = pg.locator(k).bounding_box()
            assert m["width"] >= 44 and m["height"] >= 44 and m["x"] + m["width"] <= 390, (k, m)
        _snimek(pg, "m-krizek")
        pg.tap("#toast .krizek")
        assert pg.locator("#toast.on").count() == 0
        pg.evaluate("t=>toast(t)", XSS)
        assert XSS in pg.text_content("#toast") and pg.locator("#toast img").count() == 0
        pg.tap("#toast .krizek")
        pg.tap("#tipPlocha .krizek")
        assert pg.locator("#tipPlocha").count() == 0
        pg.tap("nav button[data-v=osoby]"); pg.tap("nav button[data-v=prehled]"); pg.wait_for_selector(".cislo b")
        assert pg.locator("#tipPlocha").count() == 0
        pg.reload(); pg.wait_for_selector(".cislo b")
        assert pg.locator("#tipPlocha").count() == 0
        b.close()
    assert not chyby, chyby
