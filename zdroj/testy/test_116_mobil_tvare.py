"""2.9.3: malé náhledy tváří v seznamu osob v mobilu. Dělá je Mac správce do soukromého sdíleného repozitáře,
telefon stahuje jen písmena, která jsou zrovna vidět, a pamatuje si je."""
import base64, json, unicodedata
import numpy as np
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, sprava as S, mobil as M, tvare_mobil as TM
from test_26_spravci_opravy import svet, _sync   # noqa: F401
from test_33_mobilni_sprava import _do_repa, _spravce
from test_34_mobil_stranka import web    # noqa: F401
from test_112_mobil_nalezy import _snimek
from test_zz_audit10_m_stranka import XSS, _iphone, _otevri, _rozmery

SL = "nalezy/tvare/Lukáš Kaboň/"


@pytest.fixture(autouse=True)
def bez_nesdilenych():
    yield
    Y.nastav_nesdilet([])


def _pismena(g):
    return sorted(x[len(SL):-5] for x in g.soubory() if x.startswith(SL))


def _obsah(g, cesta):
    return g.bloby[g.soubory()[cesta]]


def _tvare(g, p):
    d = json.loads(_obsah(g, f"{SL}{p}.json"))
    assert d["hmac"] == M.podpis(d["obsah"])
    return json.loads(d["obsah"])["tvare"]


def _obraz(b):
    import cv2
    return cv2.imdecode(np.frombuffer(base64.b64decode(b), np.uint8), 1)


def test_mac_posila_nahledy(svet, monkeypatch):
    g = svet
    _spravce(g)
    osoba(unicodedata.normalize("NFD", "Šimon Prvý"), "Hokej", DATA / "obama2.jpg")
    osoba("Dan Tajný", "Hokej", DATA / "obama.jpg")
    osoba("Łukasz Bez", "Hokej", DATA / "obama.jpg")
    Y.nastav_nesdilet(["Dan Tajný"])
    pred = {p: p.read_bytes() for p in N.TVARE.rglob("*.jpg")}
    _sync()
    assert not _pismena(g)                                           # bez propojeného mobilu nic
    M.propojit(); _sync()
    assert _pismena(g) == ["_", "a", "j", "s"]
    assert not any("Tajn" in _obsah(g, k).decode("utf-8", "replace") for k in g.soubory() if k.startswith(SL))
    s = _tvare(g, "s")
    assert list(s) == [unicodedata.normalize("NFC", "Šimon Prvý")]
    assert _obraz(next(iter(s.values()))).shape == (TM.STRANA, TM.STRANA, 3)
    # na náhledu je opravdu tvář přes většinu obrázku
    import cv2
    tv = TM._detektor().detect(cv2.resize(_obraz(_tvare(g, "a")["Andrej Babis"]), (288, 288)))
    assert len(tv) == 1 and tv[0][2] > 288 * .35
    # beze změny se nic nevyrábí ani nezapisuje
    monkeypatch.setattr(TM, "nahled", lambda *a: pytest.fail("zbytečná výroba"))
    pred_repo = {k: v for k, v in g.soubory().items() if k.startswith(SL)}
    _sync()
    assert {k: v for k, v in g.soubory().items() if k.startswith(SL)} == pred_repo
    # nová osoba: vyrobí se jen její náhled, ostatní zůstanou
    delane = []
    monkeypatch.setattr(TM, "nahled", lambda p, v, d=None: delane.append(p.parent.name) or "QUJD")
    osoba("Jana Nová", "Politici", DATA / "obama_small.jpg"); _sync()
    assert len(delane) == 1 and set(_tvare(g, "j")) == {"Jana Nová", "Joe Biden"}
    # nově nesdílená osoba hned zmizí, prázdné písmeno se smaže
    Y.nastav_nesdilet(["Dan Tajný", "Joe Biden", "Šimon Prvý"]); _sync()
    assert set(_tvare(g, "j")) == {"Jana Nová"} and "s" not in _pismena(g)
    assert not (TM.MEZIPAMET / "s.json").exists() and "Biden" not in (TM.MEZIPAMET / "j.json").read_text(encoding="utf-8")
    M.odpojit(); _sync()
    assert not _pismena(g) and not TM.MEZIPAMET.exists()
    assert {p: p.read_bytes() for p in N.TVARE.rglob("*.jpg") if p in pred} == pred      # fotky v databázi beze změny


def test_dlouha_vyroba_se_rozdeli(svet, monkeypatch):
    """Co se nestihne za jednu synchronizaci, dodělá se při další; vadná fotka ostatní nezastaví."""
    g = svet
    _spravce(g); M.propojit()
    p = N.TVARE / "Politici" / "Vadný Soubor"; p.mkdir(parents=True); (p / "1.jpg").write_bytes(b"neni obrazek")
    monkeypatch.setattr(TM, "CAS", -1.0); _sync()
    assert not _pismena(g)
    monkeypatch.setattr(TM, "CAS", 20.0); _sync()
    assert {"a", "j"} <= set(_pismena(g)) and set(_tvare(g, "a")) == {"Andrej Babis"}
    assert not _tvare(g, "v") if "v" in _pismena(g) else True


def test_mobil_nahledy(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    osoba(XSS, "Politici", DATA / "biden.jpg")
    osoba("Šimon Prvý", "Hokej", DATA / "obama2.jpg")
    for i in range(30):
        osoba(f"Karel Číslo{i:02d}", "Hokej", DATA / "obama_small.jpg")
    osoba("Zdeněk Poslední", "Hokej", DATA / "obama.jpg")
    odkaz = M.propojit()["odkaz"]; _sync()
    pokus = json.loads(_obsah(g, SL + "s.json"))                  # podvržený soubor (špatný podpis) se nepoužije
    chyby, stazeno = [], []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        ctx.on("request", lambda r: stazeno.append(r.url.rsplit("/", 1)[1]) if "/git/blobs/" in r.url else None)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        shy = {p: g.soubory()[f"{SL}{p}.json"] for p in ("a", "z")}
        pg.tap("nav button[data-v=osoby]")
        pg.wait_for_selector("[data-tv] img")
        pg.wait_for_function("()=>document.querySelector('[data-tv] img').naturalWidth===96")
        r = _rozmery(pg)
        assert not r["male"] and r["sirka"] <= 390, r
        assert shy["a"] in stazeno and shy["z"] not in stazeno       # Z je až dole, zatím se nestahuje
        _snimek(pg, "m-osoby")
        pg.locator("[data-o]", has_text="Zdeněk Poslední").scroll_into_view_if_needed()
        pg.wait_for_function("()=>[...document.querySelectorAll('[data-o]')].at(-1).querySelector('[data-tv] img')")
        assert shy["z"] in stazeno
        pg.locator("[data-o]", has_text="Zdeněk Poslední").tap()
        pg.wait_for_selector("#sheet .tv.velky img"); _rozmery(pg); _snimek(pg, "m-osoba")
        pg.tap("#dZav")
        # po novém otevření se už náhledy nestahují
        stazeno.clear(); pg.reload(); pg.wait_for_selector(".cislo b"); pg.wait_for_timeout(500)
        pg.tap("nav button[data-v=osoby]"); pg.wait_for_selector("[data-tv] img")
        assert shy["a"] not in stazeno
        # podvržené náhledy (špatný podpis): zůstanou iniciály
        _do_repa(g, SL + "s.json", {**pokus, "hmac": "x"})
        pg.reload(); pg.wait_for_selector(".cislo b"); pg.wait_for_timeout(700); pg.tap("nav button[data-v=osoby]")
        pg.locator("[data-o]", has_text="Šimon Prvý").scroll_into_view_if_needed(); pg.wait_for_timeout(400)
        assert g.soubory()[SL + "s.json"] in stazeno
        t = pg.locator("[data-o]", has_text="Šimon Prvý").locator("[data-tv]")
        assert t.locator("img").count() == 0 and t.text_content() == "ŠP"
        # Mac, který náhledy ještě neposílá: seznam vypadá jako dřív
        Y.zapis_do_repa("kolegove/popisky-databaze", "main", {k: None for k in g.soubory() if k.startswith(SL)}, "x")
        pg.reload(); pg.wait_for_selector(".cislo b"); pg.wait_for_timeout(700); pg.tap("nav button[data-v=osoby]")
        assert pg.locator("[data-tv]").count() == 0 and pg.locator("[data-o]").count() > 30
        assert not pg.evaluate("()=>window.__xss")
        b.close()
    assert not chyby, chyby
