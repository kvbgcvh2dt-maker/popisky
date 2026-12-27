"""2.9.2 – „Vrátit u všech“ opravdu vrátí původní hodnotu (u správce i u kolegů), nebo řekne, že to nejde."""
import json, shutil
import pytest
from conftest import N, DATA, osoba, hlavicky_aplikace
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, server, vraceni as V, sporty as SPT
from popisky.databaze import cti_info, slozka_vyrezu
from popisky.pm import nacti_zkratky
from popisky.sdileni import _dhash_souboru
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401
import urllib.error, urllib.request


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))


@pytest.fixture
def api(monkeypatch):
    """Úpravy přes skutečné API okna – původní hodnotu ukládá server."""
    monkeypatch.setattr(server, "_sync_brzy", lambda: None)
    srv, port = server.spust_server(0)

    def f(cesta, **d):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(d).encode(), hlavicky_aplikace())
        try:
            return json.loads(urllib.request.urlopen(r).read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
    yield f
    srv.shutdown()


def _hist(typ, i=0):
    return [h for h in O.prehled()["historie"] if h["typ"] == typ][i]


def _udaje(j):
    return cti_info(S._slozka_osoby(j))


def _vrat(api, typ):
    return api("/api/sprava_sdileni", akce="vratit", id=_hist(typ)["id"])


def test_uprava_udaju_se_vrati_u_vsech(svet, api):
    _spravce(svet)
    S.uloz_osobu("Joe Biden", {"popisy": {"cs": "prezident USA"}, "strana": "Demokraté"}, cast=["popisy", "strana"])
    _sync()
    _prepni("lukas", "eva"); _sync()
    _prepni("eva", "lukas")
    api("/api/sprava", op="hromadne", jmena=["Joe Biden"], zmeny={"strana": "Omyl"})
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joe Biden", "skupina": "Politici", "strana": "Omyl", "popisy": {"cs": "herec", "en": "actor"}})
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert _udaje("Joe Biden")["popisy"] == {"cs": "herec", "en": "actor"} and _udaje("Joe Biden")["strana"] == "Omyl"
    _prepni("eva", "lukas")
    h = _hist("upravit")
    assert "prezident USA" in h["vrati"] and not h.get("nevratna")
    r = _vrat(api, "upravit")
    assert r["ok"] and r["zprava"] == ""
    assert _udaje("Joe Biden")["popisy"] == {"cs": "prezident USA"} and _udaje("Joe Biden")["strana"] == "Omyl"
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert _udaje("Joe Biden")["popisy"] == {"cs": "prezident USA"}, _udaje("Joe Biden")
    _prepni("eva", "petr"); _sync(); _sync()              # nový kolega dostane taky původní hodnotu
    assert _udaje("Joe Biden")["popisy"] == {"cs": "prezident USA"}


def test_novejsi_uprava_ma_prednost(svet, api):
    _spravce(svet)
    api("/api/sprava", op="hromadne", jmena=["Joe Biden"], zmeny={"strana": "Prvni"})
    api("/api/sprava", op="hromadne", jmena=["Joe Biden"], zmeny={"strana": "Druha"})
    prvni = _hist("upravit", 1)
    n = len(O.prehled()["historie"])
    r = api("/api/sprava_sdileni", akce="vratit", id=prvni["id"])
    assert "novější" in r["chyba"]
    assert _udaje("Joe Biden")["strana"] == "Druha" and len(O.prehled()["historie"]) == n     # nic se nezapsalo


def test_castecne_vraceni_rekne_co_zustalo(svet, api):
    _spravce(svet)
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joe Biden", "skupina": "Politici", "strana": "A", "popisy": {"cs": "x"}})
    S.uloz_osobu("Joe Biden", {"strana": "B"}, cast=["strana"])
    r = _vrat(api, "upravit")
    assert "B" in r["zprava"] and _udaje("Joe Biden")["strana"] == "B" and not _udaje("Joe Biden")["popisy"]


def test_vraceni_po_prejmenovani_osoby_a_zpet(svet, api):
    _spravce(svet)
    api("/api/sprava", op="hromadne", jmena=["Andrej Babis"], zmeny={"strana": "Omyl"})
    api("/api/sprava", op="uloz_osobu", puvodni="Andrej Babis", data={"jmeno": "Andrej Babiš", "skupina": "Politici", "strana": "Omyl"})
    r = _vrat(api, "upravit")
    assert r["ok"] and _udaje("Andrej Babiš")["strana"] == ""
    r = _vrat(api, "upravit")                              # vrácení vrácení
    assert r["ok"] and _udaje("Andrej Babiš")["strana"] == "Omyl"


def test_cisla_dresu(svet, api):
    _spravce(svet)
    S.vytvor_klub("Testov")
    S._zapis_soupisku("Testov", [("5", "Joe Biden", ""), ("7", "Andrej Babis", "")])
    _sync()
    _prepni("lukas", "eva"); _sync(); _prepni("eva", "lukas")
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joe Biden", "skupina": "Politici", "klub": "Testov", "cislo": "9"})
    _sync()
    assert ("9", "Joe Biden", "") in S._cti_soupisku("Testov")
    _prepni("lukas", "eva"); _sync()
    assert ("9", "Joe Biden", "") in S._cti_soupisku("Testov")
    _prepni("eva", "lukas")
    assert _hist("dres")["vrati"] == "Joe Biden 5"
    r = _vrat(api, "dres")
    assert r.get("ok"), r
    _sync()
    assert ("5", "Joe Biden", "") in S._cti_soupisku("Testov")
    _prepni("lukas", "eva"); _sync(); _sync()
    assert ("5", "Joe Biden", "") in S._cti_soupisku("Testov")


def test_cislo_mezitim_dostal_jiny_hrac(svet, api):
    _spravce(svet)
    S.vytvor_klub("Testov")
    S._zapis_soupisku("Testov", [("5", "Joe Biden", "")])
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joe Biden", "skupina": "Politici", "klub": "Testov", "cislo": "9"})
    S._zapis_soupisku("Testov", [("9", "Joe Biden", ""), ("5", "Andrej Babis", "")])
    r = _vrat(api, "dres")
    assert "jiný hráč" in r["chyba"] and not _hist("dres")["vraceno"]
    assert sorted(S._cti_soupisku("Testov")) == [("5", "Andrej Babis", ""), ("9", "Joe Biden", "")]


@pytest.mark.parametrize("od_kolegy", [False, True])
def test_smazana_fotka_se_vrati_z_kose(svet, api, od_kolegy):
    """Fotka správce i fotka převzatá od kolegy (ten ji po smazání už nemá)."""
    _spravce(svet); _sync()
    if od_kolegy:
        _prepni("lukas", "eva"); _sync()
        shutil.copy(DATA / "obama2.jpg", S._slozka_osoby("Joe Biden") / "druha.jpg"); _sync()
        _prepni("eva", "lukas"); _sync()
    else:
        shutil.copy(DATA / "obama2.jpg", S._slozka_osoby("Joe Biden") / "druha.jpg"); _sync()
        _prepni("lukas", "eva"); _sync(); _prepni("eva", "lukas")
    h = _dhash_souboru(DATA / "obama2.jpg")
    je = lambda: sum(bin(_dhash_souboru(S.cesta_fotky("Joe Biden", f)) ^ h).count("1") <= 6
                     for f in S.fotky_osoby("Joe Biden"))
    assert je() == 1
    f = next(f for f in S.fotky_osoby("Joe Biden") if bin(_dhash_souboru(S.cesta_fotky("Joe Biden", f)) ^ h).count("1") <= 6)
    api("/api/sprava", op="smaz_fotku", jmeno="Joe Biden", soubor=f); _sync()
    _prepni("lukas", "eva"); _sync()
    assert je() == 0
    _prepni("eva", "lukas")
    r = _vrat(api, "smazat_tvar")
    assert r.get("ok"), r
    assert je() == 1
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert je() == 1
    _prepni("eva", "petr"); _sync(); _sync()
    assert je() == 1


def test_fotka_uz_neni_v_kosi(svet, api):
    _spravce(svet)
    api("/api/sprava", op="smaz_fotku", jmeno="Joe Biden", soubor=S.fotky_osoby("Joe Biden")[0])
    shutil.rmtree(S.KOS)
    r = _vrat(api, "smazat_tvar")
    assert "koši" in r["chyba"] and not _hist("smazat_tvar")["vraceno"]


def test_zapomenuta_naucena_tvar(svet, api):
    from test_73_sdileni_naucene import _nauc, _vyrez
    _spravce(svet)
    _nauc("Joe Biden", _vyrez("biden.jpg"))
    sl = slozka_vyrezu("joe biden") / "plus"
    f = next(sl.glob("*.jpg"))
    r = api("/api/sprava", op="zapomen_vyrez", jmeno="Joe Biden", typ="plus", id=f.stem)
    assert r["sdileni"] == "oprava" and not list(sl.glob("*.jpg")) and S.nacti_zapomenute()
    assert _vrat(api, "smazat_tvar").get("ok")
    assert [x.name for x in sl.glob("*.jpg")] == [f.name] and not S.nacti_zapomenute()


def test_kluby_skupiny_strany(svet, api):
    _spravce(svet)
    S.vytvor_klub("Testov"); S.vytvor_skupinu("Hokej"); S.vytvor_skupinu("Zvláštní")
    api("/api/sprava", op="zkratka_klubu", klub="Testov", zkratka="T")
    api("/api/sprava", op="zkratka_klubu", klub="Testov", zkratka="X")
    assert _vrat(api, "klub").get("ok") and nacti_zkratky()["Testov"] == "T"
    api("/api/sprava", op="sport_klubu", klub="Testov", sport="Hokej")
    assert _vrat(api, "klub").get("ok") and SPT.sport_klubu("Testov")[0] == ""
    api("/api/sprava", op="prejmenuj_klub", stary="Testov", novy="Testov B")
    assert _vrat(api, "klub").get("ok") and S._kluby() == ["Testov"] and nacti_zkratky()["Testov"] == "T"
    typ = SPT.typ_skupiny("Zvláštní")
    api("/api/sprava", op="typ_skupiny", skupina="Zvláštní", typ="tym")
    assert SPT.typ_skupiny("Zvláštní") == "tym"
    assert _vrat(api, "skupina").get("ok") and SPT.typ_skupiny("Zvláštní") == typ
    api("/api/sprava", op="prejmenuj_skupinu", stary="Politici", novy="Politika")
    assert _vrat(api, "skupina").get("ok") and S._slozka_osoby("Joe Biden").parent.name == "Politici"
    S.uloz_osobu("Joe Biden", {"strana": "Stara"}, cast=["strana"])
    api("/api/sprava", op="prejmenuj_stranu", stary="Stara", novy="Nova")
    assert _vrat(api, "strana").get("ok") and _udaje("Joe Biden")["strana"] == "Stara"
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert S._kluby() == ["Testov"] and nacti_zkratky()["Testov"] == "T" and _udaje("Joe Biden")["strana"] == "Stara"
    assert S._slozka_osoby("Joe Biden").parent.name == "Politici" and SPT.typ_skupiny("Zvláštní") == typ


def test_slouceni_nazvu_a_smazani_se_nenabizi(svet, api):
    _spravce(svet)
    for k in ("A klub", "B klub"):
        S.vytvor_klub(k)
    api("/api/sprava", op="prejmenuj_klub", stary="A klub", novy="B klub")        # název už existuje = sloučení
    assert _hist("klub")["nevratna"] and "chyba" in _vrat(api, "klub")
    api("/api/sprava", op="smaz_klub", nazev="B klub")
    assert _hist("klub")["nevratna"] and _hist("klub")["proc"] == "nejde"


def test_starsi_oprava_nic_neslibuje(svet, api):
    _spravce(svet)
    O.zaznamenej("upravit", {"jmeno": "Joe Biden", "zmeny": {"strana": "X"}})
    O.zaznamenej("smazat_tvar", {"jmeno": "Joe Biden", "dhash": "ff"})
    for t in ("upravit", "smazat_tvar"):
        assert _hist(t)["nevratna"] and _hist(t)["proc"] == "stara" and _hist(t)["vrati"] == ""
        assert "starší verzi" in _vrat(api, t)["chyba"]


def test_vadna_puvodni_hodnota_opravu_nezneplatni():
    for p in (None, 5, [], {"strana": 5}, {"jine": "x"}, [["a", "b", "c"]]):
        for typ, d in (("upravit", {"jmeno": "A", "zmeny": {"strana": "X"}}), ("dres", {"klub": "K", "hraci": [["A", "5"]]}),
                       ("smazat_tvar", {"jmeno": "A", "dhash": "ff"}), ("klub", {"akce": "zkratka", "klub": "K", "zkratka": "X"}),
                       ("klub", {"akce": "prejmenovat", "z": "A", "na": "B"})):
            o = {"typ": typ, "data": dict(d, pred=p)}
            assert O._platna_data(typ, o["data"]) and not V.vratna(o) and V.popis(o) == ""


def test_schvaleny_navrh_kolegy_se_starsi_verzi_jde_vratit(svet, api):
    """Návrh bez původní hodnoty (starší verze, mobil): doplní se z databáze správce při schválení."""
    S.uloz_osobu("Joe Biden", {"strana": "Puvodni"}, cast=["strana"])
    _spravce(svet); _sync()
    _prepni("lukas", "eva"); _sync()
    O.zaznamenej("upravit", {"jmeno": "Joe Biden", "zmeny": {"strana": "Navrzena"}}); _sync()
    _prepni("eva", "lukas"); _sync()
    api("/api/sprava_sdileni", akce="schvalit_navrh", id=O.prehled()["navrhy"][0]["id"])
    assert _udaje("Joe Biden")["strana"] == "Navrzena" and "Puvodni" in _hist("upravit")["vrati"]
    # vrácení z mobilu = schválené „zrusit“: vrátí se i hodnota
    O.schval_navrh({"id": "m1", "typ": "zrusit", "data": {"id": _hist("upravit")["id"]}, "kdo": "mobil"})
    assert _udaje("Joe Biden")["strana"] == "Puvodni"
    _sync(); _prepni("lukas", "eva"); _sync(); _sync()
    assert _udaje("Joe Biden")["strana"] == "Puvodni"


def test_prejmenovani_zpet_na_obsazene_jmeno_nikoho_neslouci(svet, api):
    _spravce(svet)
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joseph Biden", "skupina": "Politici"})
    osoba("Joe Biden", "Politici", DATA / "obama2.jpg")
    r = _vrat(api, "prejmenovat")
    assert "už v databázi je" in r["chyba"]
    assert {"Joe Biden", "Joseph Biden"} <= _lide() and not _hist("prejmenovat")["vraceno"]


def test_prejmenovani_ktere_uz_nekdo_vratil_rucne(svet, api):
    _spravce(svet)
    api("/api/sprava", op="uloz_osobu", puvodni="Joe Biden", data={"jmeno": "Joseph Biden", "skupina": "Politici"})
    prvni = _hist("prejmenovat")["id"]
    api("/api/sprava", op="uloz_osobu", puvodni="Joseph Biden", data={"jmeno": "Joe Biden", "skupina": "Politici"})
    n = len(O.prehled()["historie"])
    assert "novější" in api("/api/sprava_sdileni", akce="vratit", id=prvni)["chyba"]
    assert "Joe Biden" in _lide() and len(O.prehled()["historie"]) == n
