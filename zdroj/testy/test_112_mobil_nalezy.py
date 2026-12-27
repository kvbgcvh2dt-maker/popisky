"""2.9.2: mobil v Kontrole ukazuje totéž co Mac. Mac správce ukládá své nálezy (duplicity, kvalita, skryté)
podepsané párovacím klíčem do nalezy/<jméno>.json, mobil je přebírá a „v pořádku“ / „různí lidé“ posílá zpět."""
import json, os, time, unicodedata
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, mobil as M, kvalita as KV, nalezy_mobil as NM
from popisky.duplicity import najdi, nejsou_stejni
from test_26_spravci_opravy import svet, _prepni, _sync   # noqa: F401
from test_33_mobilni_sprava import _do_repa, _navrh_z_mobilu, _parovani, _spravce
from test_34_mobil_stranka import web    # noqa: F401
from test_zz_audit10_m_stranka import XSS, _iphone, _odeslat, _otevri, _rozmery

CESTA = "nalezy/Lukáš Kaboň.json"
SNIMKY = os.environ.get("SNIMKY")


def _nalezy(g, cesta=CESTA):
    s = json.loads(g.bloby[g.soubory()[cesta]])
    assert M.podpis(s["obsah"]) == s["hmac"]
    return json.loads(s["obsah"])


def _lide_s_nalezy():
    osoba("Dominik Pavlat", "Politici", DATA / "obama.jpg")
    osoba("Dominik Pavlak", "Politici", DATA / "biden.jpg")
    osoba("Jakub Kolar", "Politici", DATA / "obama2.jpg")
    osoba("Jakub Kovar", "Politici", DATA / "alex-lacamoire.png")
    osoba("Kaka", "Politici", DATA / "obama_small.jpg")
    osoba(unicodedata.normalize("NFD", "Papalelé"), "Politici", DATA / "two_people.jpg")
    osoba("JAN VELKY", "Politici", DATA / "obama2.jpg")


def _nahraj(g):
    """Kolik zápisů do repozitáře synchronizace udělala."""
    pred = len(g.pozadavky)
    _sync_bez_vynuceni()
    return sum(1 for m, c in g.pozadavky[pred:] if m == "PATCH")


def _sync_bez_vynuceni():
    Y.synchronizovat(lambda *_: None)


def test_mac_uklada_nalezy_jen_s_mobilem_a_jen_pri_zmene(svet):
    g = svet
    _spravce(g)
    _lide_s_nalezy()
    _sync()
    assert not any(k.startswith("nalezy/") for k in g.soubory())          # bez mobilu se nic neukládá
    M.propojit()
    _sync()
    d = _nalezy(g)
    assert d["duplicity"] == json.loads(json.dumps(najdi())) and len(d["duplicity"]) == 2
    kv = KV.kontrola()
    assert d["kvalita"] == kv["nalezy"] and d["kvalita_celkem"] == kv["celkem"] and d["skryte"] == []
    _sync_bez_vynuceni()
    assert _nahraj(g) == 0                                                # beze změny se nezapisuje
    # skrytí na Macu a „různí lidé“ se na mobil dostanou při další synchronizaci
    KV.v_poradku("jmeno|Kaka")
    nejsou_stejni("Jakub Kolar", "Jakub Kovar")
    assert _nahraj(g) == 1
    d = _nalezy(g)
    assert [x["jmeno"] for x in d["skryte"]] == ["Kaka"] and "Kaka" not in [x["jmeno"] for x in d["kvalita"]]
    assert len(d["duplicity"]) == 1 and d["ruzni"] == [["Jakub Kolar", "Jakub Kovar"]]
    # smazaný nebo přepsaný soubor se obnoví; jednou za 6 hodin se obnoví i čas
    _do_repa(g, CESTA, {"obsah": "{}", "hmac": "x"})
    assert _nahraj(g) == 1 and _nalezy(g)["skryte"]
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav(); s["nalezy_mobil"]["cas"] -= NM.INTERVAL + 1; Y._uloz_stav(s)
    assert _nahraj(g) == 1
    # nové propojení = nový podpis; odpojení soubor smaže
    stary = json.loads(g.bloby[g.soubory()[CESTA]])["hmac"]
    M.propojit(); _sync()
    assert _nalezy(g) and json.loads(g.bloby[g.soubory()[CESTA]])["hmac"] != stary
    M.odpojit(); _sync()
    assert CESTA not in g.soubory() and "nalezy_mobil" not in Y.nacti_stav()


def test_zmena_jmena_presune_soubor(svet):
    g = svet
    _spravce(g); _lide_s_nalezy(); M.propojit(); _sync()
    N.nastav_hodnotu("SDILENI_JMENO", "Lukas K")
    _sync()
    nalezy = [k for k in g.soubory() if k.startswith("nalezy/")]
    assert [k for k in nalezy if "/tvare/" not in k] == ["nalezy/Lukas K.json"]
    nahledy = [k for k in nalezy if "/tvare/" in k]                     # 2.9.3: náhledy tváří se přestěhují taky
    assert nahledy and all(k.startswith("nalezy/tvare/Lukas K/") for k in nahledy)


def test_nesdilena_osoba_v_nalezech_neni(svet):
    g = svet
    _spravce(g); _lide_s_nalezy()
    osoba("Hokejista Prvni", "Hokej", DATA / "obama.jpg"); osoba("Hokejista Druhy", "Hokej", DATA / "biden.jpg")
    S._zapis_soupisku("HC Test", [("9", "Hokejista Prvni", ""), ("9", "Hokejista Druhy", "")])
    Y.nastav_nesdilet(["Kaka", "Dominik Pavlak", "Hokejista Druhy"])
    nejsou_stejni("Dominik Pavlak", "Dominik Pavlat")
    KV.v_poradku("jmeno|Kaka")
    M.propojit(); _sync()
    text = json.dumps(_nalezy(g), ensure_ascii=False)
    assert "Kaka" not in text and "Pavlak" not in text and "Druhy" not in text, text
    assert _nalezy(g)["jen_mac"] >= 1
    Y.nastav_nesdilet([])


def test_pokyn_z_mobilu(svet):
    g = svet
    _spravce(g); _lide_s_nalezy()
    par = _parovani(M.propojit()["odkaz"]); _sync()
    _do_repa(g, "navrhy/aa01.json", _navrh_z_mobilu(par, "aa01", "nalez", {"akce": "v_poradku", "klic": "jmeno|Kaka"}))
    _do_repa(g, "navrhy/aa02.json", _navrh_z_mobilu(par, "aa02", "nalez", {"akce": "ruzni", "a": "Jakub Kolar", "b": "Jakub Kovar"}))
    # podvržený (jiný klíč) a nesmyslný pokyn
    _do_repa(g, "navrhy/aa03.json", _navrh_z_mobilu(par, "aa03", "nalez", {"akce": "v_poradku", "klic": "jmeno|JAN VELKY"}, podpis_klic=b"x" * 32))
    _do_repa(g, "navrhy/aa04.json", _navrh_z_mobilu(par, "aa04", "nalez", {"akce": "smazat", "klic": "x"}))
    hl = []
    Y.synchronizovat(hl.append, vynutit=True)
    assert KV._ignor() == {"jmeno|Kaka"} and len(najdi()) == 1
    assert sum("Z mobilu" in h for h in hl) == 2, hl
    assert not {"navrhy/aa01.json", "navrhy/aa02.json"} & set(g.soubory())
    assert {"aa01", "aa02"} <= set(_nalezy(g)["vyrizene"])                # mobil pozná, že je provedeno
    # správce nález na Macu vrátí; zopakovaný starý pokyn už nic nezmění
    KV.vrat("jmeno|Kaka")
    _do_repa(g, "navrhy/aa01.json", _navrh_z_mobilu(par, "aa01", "nalez", {"akce": "v_poradku", "klic": "jmeno|Kaka"}))
    _sync()
    assert KV._ignor() == set() and "navrhy/aa01.json" not in g.soubory()
    assert not Y.nacti_stav().get("navrhy"), "pokyn mobilu se nesmí nabízet jako návrh kolegy"


def _snimek(pg, nazev, **kw):
    if SNIMKY:
        pg.wait_for_timeout(350)
        pg.screenshot(path=f"{SNIMKY}/{nazev}.png", **kw)


def test_mobil_ukazuje_totez_co_mac(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); _lide_s_nalezy()
    osoba(XSS, "Politici", DATA / "biden.jpg")
    papa = next(x["klic"] for x in KV.kontrola()["nalezy"] if x["jmeno"].startswith("Papalel"))
    KV.v_poradku(papa)
    odkaz = M.propojit()["odkaz"]; _sync()
    # starší kolega se stranou jinak: rozdíl mezi kolegy se ukáže, ale nepočítá
    _do_repa(g, "clenove/Ota Starý/info.json", {"casti": [], "otisk": "x", "datum": "2026-12-20 10:00", "verze_programu": "2.8.0",
             "osoby": [{"j": "Joe Biden", "s": "Reportáž", "f": 1}]})
    chyby = []

    def na_macu():
        return len(najdi()) + KV.kontrola()["celkem"]

    def pocet(pg):
        b = pg.locator("#bKontrola")
        return int(b.text_content()) if b.is_visible() else 0
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        assert pocet(pg) == na_macu() > 0
        assert pg.locator(".cislo b").nth(2).text_content() == str(na_macu())
        pg.tap("nav button[data-v=kontrola]"); pg.wait_for_selector("[data-i]")
        txt = pg.text_content("#obsah")
        assert "Stejné nálezy jako na Macu" in txt and "Joe Biden: různé skupiny" in pg.text_content("#rozdily")
        assert "Skryté jako v pořádku · 1" in txt and "Podobná jména" not in txt
        assert pg.evaluate("window.__xss") is None and pg.locator("img").count() == 0
        r = _rozmery(pg); assert not r["male"] and r["sirka"] <= 390, r
        _snimek(pg, "kontrola", full_page=True)
        # duplicita: různí lidé (hlavní tlačítko), sloučení se ptá ještě jednou
        pg.locator("[data-i]", has_text="Pavlat").first.tap(); pg.wait_for_selector("#vRuzni")
        assert "pri" in pg.get_attribute("#vRuzni", "class") and not pg.get_attribute("#vSl", "class")
        r = _rozmery(pg); assert not r["male"] and r["sheet"] <= 390, r
        _snimek(pg, "duplicita")
        pg.tap("#vSl"); pg.wait_for_selector("#xOk")
        assert "nejde vrátit" in pg.text_content("#sheet")
        _snimek(pg, "slouceni")
        pg.tap("#xZ"); pg.wait_for_selector("#vRuzni")
        _odeslat(pg, "#vRuzni")
        assert pg.locator("[data-i]", has_text="Pavlat").count() == 0      # zmizí hned
        # kvalita: v pořádku a vrácení skrytého (jméno z macOS je rozložené, klíč se nesmí změnit)
        pg.locator("[data-i]", has_text="Kaka").first.tap(); pg.wait_for_selector("#vOk")
        _snimek(pg, "kvalita")
        _odeslat(pg, "#vOk")
        pg.locator("[data-i]", has_text="Papalelé").first.tap(); pg.wait_for_selector("#vZpet")
        _odeslat(pg, "#vZpet")
        # celé velkými: Upravit předvyplní opravené jméno; nález pak čeká na Mac
        pg.locator("[data-i]", has_text="JAN VELKY").first.tap(); pg.tap("#vUpr"); pg.wait_for_selector("#pOk")
        assert pg.input_value("#pN") == "Jan Velky"
        pg.fill("#pN", "Jan Velký")
        _odeslat(pg, "#pOk")
        assert "čeká na Mac" in pg.locator("[data-i]", has_text="JAN VELKY").first.text_content()
        pred = pocet(pg)
        # znovu načtená stránka před synchronizací Macu: odeslané pokyny pořád platí
        pg.reload(); pg.wait_for_selector(".cislo b"); pg.locator("#stav", has_text="načteno").wait_for()
        assert pocet(pg) == pred
        # Mac pokyny provede a oba ukazují totéž
        _sync()
        assert papa not in KV._ignor() and "jmeno|Kaka" in KV._ignor()
        pg.tap("nav button[data-v=kontrola]"); pg.tap("#obnov")
        pg.locator("#obsah [data-i]", has_text="JAN VELKY").wait_for(state="detached")
        assert pocet(pg) == na_macu()
        txt = pg.text_content("#obsah")
        assert "Skryté jako v pořádku · 1" in txt and "Kaka" in txt and "Pavlat" not in txt.split("Chybí funkce")[0]
        pg.tap("nav button[data-v=historie]"); pg.wait_for_selector(".tag.g")
        assert pg.locator("#obsah .card").first.locator(".tag.g").count() == 4
        b.close()
    assert not chyby, chyby


def test_starsi_mac_podvrzene_a_zastarale_nalezy(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); _lide_s_nalezy(); _sync()
    odkaz = M.propojit()["odkaz"]                                          # Mac nálezy ještě neposlal (starší verze)
    chyby = []

    def znovu(pg):
        pg.evaluate("()=>{document.querySelector('#zdrojNalezu').id='stary'; document.querySelector('#obnov').click()}")
        pg.wait_for_selector("#zdrojNalezu")
        return pg.text_content("#zdrojNalezu"), pg.text_content("#obsah")
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        pg.tap("nav button[data-v=kontrola]"); pg.wait_for_selector("[data-i]")
        assert "hledá sám" in pg.text_content("#zdrojNalezu") and "Podobná jména: Jakub Kolar / Jakub Kovar" in pg.text_content("#obsah")
        _snimek(pg, "starsi_mac")
        prazdne = {"format": 1, "duplicity": [], "kvalita": [], "kvalita_celkem": 0, "skryte": [], "ruzni": [], "jen_mac": 0, "vyrizene": [], "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")}
        _do_repa(g, "nalezy/Cizi.json", {"obsah": json.dumps(prazdne), "hmac": "AAAA"})
        _do_repa(g, "nalezy/Rozbity.json", ["x"])
        assert "hledá sám" in znovu(pg)[0]                                 # cizí podpis se nepoužije
        _sync()
        assert "Stejné nálezy jako na Macu" in znovu(pg)[0]
        d = _nalezy(g); d["kdy"] = "2026-01-02T08:30:00"; d["jen_mac"] = 3
        o = json.dumps(d, ensure_ascii=False)
        _do_repa(g, CESTA, {"obsah": o, "hmac": M.podpis(o)})
        z, txt = znovu(pg)
        assert "starší stav" in z and "2. 1." in z and "(3)" in z and "Pavlat" in txt
        _snimek(pg, "zastarale")
        b.close()
    assert not chyby, chyby


def test_vratit_jen_kdyz_je_co_obnovit(svet, web):
    """Mobil nabídne vrácení jen u oprav, které Mac umí opravdu vrátit (nesou původní hodnotu data.pred)."""
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g); _sync()
    odkaz = M.propojit()["odkaz"]; _sync()
    pred = {"strana": "Stará", "popisy": {"cs": "poslanec"}}
    for i, (typ, data) in enumerate([
            ("upravit", {"jmeno": "Ada Bez", "zmeny": {"strana": "X"}}),
            ("upravit", {"jmeno": "Ada Pred", "zmeny": {"strana": "X"}, "pred": pred}),
            ("dres", {"klub": "HC Test", "hraci": [["Jan Hrac", "9"]], "pred": [["Jan Hrac", "7"]]}),
            ("klub", {"akce": "prejmenovat", "z": "K1", "na": "K2", "pred": {"slouceno": True}}),
            ("klub", {"akce": "prejmenovat", "z": "K4", "na": "K5", "pred": {"slouceno": False}}),
            ("klub", {"akce": "zkratka", "klub": "K3", "zkratka": "Z", "pred": {"zkratka": "Q"}}),
            ("sloucit", {"z": "Eva A", "do": "Eva B"}),
            ("prejmenovat", {"z": "Ota A", "na": "Ota B"})]):
        _do_repa(g, f"opravy/2026122{i}T100000-ab{i}.json", {"id": f"ab{i}", "typ": typ, "data": data, "kdo": "Lukáš Kaboň", "kdy": f"2026-12-2{i}T10:00:00"})
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        pg.tap("nav button[data-v=historie]"); pg.wait_for_selector("[data-v] small")
        r = lambda co: pg.locator("#obsah [data-v]", has_text=co).first
        for co in ("Ada Bez", "K1 → K2", "Eva A"):
            assert "nevratné" in r(co).text_content(), co
        for co, puv in (("Ada Pred", "strana Stará, funkce cs poslanec"), ("HC Test", "Jan Hrac 7"), ("K3", "zkratka Q"), ("K4 → K5", "K5 → K4"), ("Ota A", "přejmenuje zpět")):
            assert "nevratné" not in r(co).text_content()
            r(co).tap(); pg.wait_for_selector("#rOk")
            assert puv in pg.text_content("#sheet"), pg.text_content("#sheet")
            pg.tap("#rZ")
        b.close()
    assert not chyby, chyby
