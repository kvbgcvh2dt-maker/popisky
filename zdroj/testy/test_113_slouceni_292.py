"""2.9.2 – místa, kde se potkávají Zdraví databáze, nálezy pro mobil a Vrátit u všech."""
from conftest import N, DATA, osoba
from test_26_spravci_opravy import svet    # noqa: F401
from test_34_mobil_stranka import web    # noqa: F401
from popisky import kvalita as KV, nalezy_mobil as NM, sprava as S, zdravi as ZD


def _z_mobilu(i, **data):
    p = {"id": i, "typ": "nalez", "data": data}
    assert NM.platny(p)
    NM.proved(p, lambda *_a: None)


def _typy():
    return {x["typ"]: x["pocet"] for x in ZD.prehled()["ukoly"]}


def test_v_poradku_z_mobilu_zvedne_zdravi():
    osoba("Jan Novotný", "Politici", DATA / "obama.jpg"); osoba("Jan Novotnýý", "Politici", DATA / "obama.jpg")
    osoba("Emil Bezfotky", "Politici")
    assert _typy() == {"duplicity": 1, "bez_fotky": 1}
    klic, = [x["klic"] for x in NM.sestav()["kvalita"] if x["typ"] == "bez_fotky"]
    _z_mobilu("a1", akce="v_poradku", klic=klic)
    assert _typy() == {"duplicity": 1}
    _z_mobilu("a2", akce="ruzni", a="Jan Novotný", b="Jan Novotnýý")
    assert _typy() == {} and ZD.prehled()["skore"] == 100
    _z_mobilu("a3", akce="vratit", klic=klic)
    assert _typy() == {"bez_fotky": 1}


def test_mobil_a_mac_maji_stejne_pocty():
    osoba("Jan Novotný", "Politici", DATA / "obama.jpg"); osoba("Jan Novotnýý", "Politici", DATA / "obama.jpg")
    osoba("Emil Bezfotky", "Politici"); osoba("KAREL VELKÝ", "Politici", DATA / "obama.jpg")
    S.vytvor_klub("HC Domácí", "Hokej"); S.vytvor_klub("HC Domácí Město", "Hokej")
    m, z = NM.sestav(), _typy()
    assert z["duplicity"] == len(m["duplicity"])
    for typ in ("bez_fotky", "jmeno"):
        assert z[typ] == sum(1 for x in m["kvalita"] if x["typ"] == typ and x["vaha"] >= 1)
    # skrytá dvojice klubů patří ke Klubům (v mobilu „Nejsou stejné“), do Kvality se nesmí přimíchat
    d, = m["dvojnici"]
    KV.v_poradku(d["klic"])
    n = NM.sestav()
    assert (n["dvojnici"], n["dvojnici_skryte"]) == ([], [d]) and "dvojnici" not in _typy()
    jine = ("dvojnici", "dvojnici_skryte", "zdravi")
    assert {k: v for k, v in n.items() if k not in jine} == {k: v for k, v in m.items() if k not in jine}


def test_vratit_z_mobilu_skutecne_opravy(svet, web, monkeypatch):
    """Opravy z okna Macu → mobil nabídne vrácení přesně tam, kde ho umí Mac → klepnutí → Mac hodnotu obnoví."""
    from playwright.sync_api import sync_playwright
    from test_26_spravci_opravy import _sync
    from test_33_mobilni_sprava import _spravce
    from test_zz_audit10_m_stranka import _iphone, _otevri
    from popisky import mobil as M, opravy as O, server
    from popisky.pm import nacti_zkratky
    from conftest import hlavicky_aplikace
    import json
    import urllib.request
    monkeypatch.setattr(server, "_sync_brzy", lambda *_a: None)
    _spravce(svet)
    for k in ("HC Domácí", "HC Hosté", "HC Hosté B"):
        S.vytvor_klub(k, "Hokej")
    odkaz = M.propojit()["odkaz"]; _sync()
    srv, port = server.spust_server(0)
    chyby = []
    try:
        for d in ({"op": "zkratka_klubu", "klub": "HC Domácí", "zkratka": "Q"},
                  {"op": "hromadne", "jmena": ["Joe Biden"], "zmeny": {"strana": "Omyl"}},
                  {"op": "prejmenuj_klub", "stary": "HC Domácí", "novy": "HC Přejmenovaný"},
                  {"op": "prejmenuj_klub", "stary": "HC Hosté B", "novy": "HC Hosté"}):        # = sloučení, nevratné
            r = urllib.request.Request(f"http://127.0.0.1:{port}/api/sprava", json.dumps(d).encode(), hlavicky_aplikace())
            urllib.request.urlopen(r).read()
        _sync()
        assert "HC Přejmenovaný" in S._kluby()
        with sync_playwright() as p:
            b, ctx = _iphone(p)
            pg = _otevri(ctx, svet, web, odkaz, chyby)
            pg.tap("nav button[data-v=historie]"); pg.wait_for_selector("[data-v] small")
            mac = {(h["typ"], h["data"].get("akce", "")): not h.get("nevratna") for h in O.prehled()["historie"]
                   if h["data"].get("z") != "HC Hosté B"}
            assert mac == {("klub", "zkratka"): True, ("upravit", ""): True, ("klub", "prejmenovat"): True}
            for co, jde in (("HC Domácí: zkratka", True), ("Joe Biden", True), ("HC Domácí → HC Přejmenovaný", True),
                            ("HC Hosté B", False)):
                assert ("nevratné" not in pg.locator("#obsah [data-v]", has_text=co).first.text_content()) == jde, co
            assert next(h for h in O.prehled()["historie"] if h["data"].get("z") == "HC Hosté B").get("nevratna")
            pg.locator("#obsah [data-v]", has_text="HC Domácí → HC Přejmenovaný").first.tap(); pg.wait_for_selector("#rOk")
            assert "HC Přejmenovaný → HC Domácí" in pg.text_content("#sheet")
            pg.tap("#rOk"); pg.wait_for_timeout(1500)
            b.close()
        assert not chyby, chyby
        _sync()
        assert "HC Domácí" in S._kluby() and "HC Přejmenovaný" not in S._kluby()
        assert nacti_zkratky().get("HC Domácí") == "Q"                   # novější jiná oprava zůstala
        assert {x["nazev"] for x in ZD.kluby()["kluby"]} >= {"HC Domácí", "HC Hosté"}
    finally:
        srv.shutdown()
