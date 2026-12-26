"""Audit 10 M (25. 12. 2026): správa z mobilu – strana Macu správce.
Schválení / zamítnutí návrhu kolegy z mobilu, vrácení opravy z mobilu, ochrana proti zopakování starého
podepsaného návrhu a podoby jmen v jazycích v přehledu pro mobil."""
import json, time
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, mobil as M
from popisky.databaze import cti_info
from test_26_spravci_opravy import svet, _prepni, _sync, _lide   # noqa: F401
from test_33_mobilni_sprava import _do_repa, _parovani, _navrh_z_mobilu, _spravce


def _navrh_kolegy(g):
    """Petr (kolega, ne správce) přejmenuje Bidena → návrh v repozitáři."""
    _prepni("lukas", "petr"); _sync()
    S.uloz_osobu("Joe Biden", {"jmeno": "Joseph Biden"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joseph Biden"}) == "navrh"
    _sync()
    _prepni("petr", "lukas"); _sync()
    navrhy = Y.nacti_stav()["navrhy"]
    assert len(navrhy) == 1
    return next(iter(navrhy.values()))


def test_schvaleni_navrhu_kolegy_z_mobilu(svet):
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    n = _navrh_kolegy(g)
    _do_repa(g, "navrhy/mv1.json", _navrh_z_mobilu(par, "mv1", "vyridit_navrh",
             {"navrh": n["id"], "vysledek": "schvalit", "typ": n["typ"], "data": n["data"]}))
    hl = []
    Y.synchronizovat(hl.append, vynutit=True)
    assert any("schválen návrh" in h for h in hl), hl
    assert "Joseph Biden" in _lide() and "Joe Biden" not in _lide()
    assert not any(k.startswith("navrhy/") for k in g.soubory()), g.soubory().keys()
    assert not Y.nacti_stav()["navrhy"]
    opravy = [json.loads(g.bloby[s]) for k, s in g.soubory().items() if k.startswith("opravy/")]
    assert len(opravy) == 1 and opravy[0]["navrhl"] == "Petr Novák" and SP.podpis_plati(opravy[0])
    _prepni("lukas", "eva"); _sync()
    assert "Joseph Biden" in _lide() and "Joe Biden" not in _lide()


def test_zamitnuti_navrhu_kolegy_z_mobilu(svet):
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    n = _navrh_kolegy(g)
    _do_repa(g, "navrhy/mv2.json", _navrh_z_mobilu(par, "mv2", "vyridit_navrh", {"navrh": n["id"], "vysledek": "zamitnout"}))
    _sync()
    assert "Joe Biden" in _lide()
    soubory = g.soubory()
    assert not any(k.startswith("navrhy/") for k in soubory) and f"vyrizene/{n['id']}.json" in soubory
    assert not any(k.startswith("opravy/") for k in soubory)


def test_zmeneny_navrh_kolegy_se_ze_mobilu_neschvali(svet):
    """Kolega návrh mezitím přepsal (jiné jméno) – schválení z mobilu platí jen pro obsah, který správce viděl."""
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    n = _navrh_kolegy(g)
    _do_repa(g, f"navrhy/{n['id']}.json", dict(n, data={"z": "Joe Biden", "na": "Podvrh"}))
    _do_repa(g, "navrhy/mv3.json", _navrh_z_mobilu(par, "mv3", "vyridit_navrh",
             {"navrh": n["id"], "vysledek": "schvalit", "typ": n["typ"], "data": n["data"]}))
    _sync()
    assert "Joe Biden" in _lide() and "Podvrh" not in _lide() and "Joseph Biden" not in _lide()
    assert n["id"] in Y.nacti_stav()["navrhy"]                       # zůstane ke schválení v okně
    assert "navrhy/mv3.json" not in g.soubory()


def test_stary_navrh_z_mobilu_se_sam_neprovede(svet):
    """Zkopírovaný starý návrh (po vypršení evidence vyřízených) se už sám nepodepíše – jen návrh ke schválení."""
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    stary = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 60 * 86400))
    _do_repa(g, "navrhy/st1.json", _navrh_z_mobilu(par, "st1", "smazat_osobu", {"jmeno": "Joe Biden"}, kdy=stary))
    _sync()
    assert "Joe Biden" in _lide() and "st1" in Y.nacti_stav()["navrhy"]


def test_vraceni_smazani_z_mobilu(svet):
    """Opravy → Vrátit: mobil pošle „zrusit“ (u smazání s návratem z koše) – osoba se vrátí u správce i u kolegů."""
    g = svet
    _spravce(g)
    _prepni("lukas", "eva"); _sync(); _prepni("eva", "lukas")
    par = _parovani(M.propojit()["odkaz"])
    _do_repa(g, "navrhy/sm1.json", _navrh_z_mobilu(par, "sm1", "smazat_osobu", {"jmeno": "Joe Biden"}))
    _sync()
    assert "Joe Biden" not in _lide()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" not in _lide()
    _prepni("eva", "lukas")
    oid = next(o["id"] for o in Y.nacti_stav()["opravy"].values() if o["typ"] == "smazat_osobu")
    _do_repa(g, "navrhy/zr1.json", _navrh_z_mobilu(par, "zr1", "zrusit", {"id": oid, "z_kose": "ano"}))
    _sync(); _sync()
    assert "Joe Biden" in _lide()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" in _lide()


def test_vraceni_upravy_z_mobilu_obnovi_udaje_od_kolegu(svet):
    """Vrácení úpravy údajů schválené z mobilu: data kolegů se musí sloučit znovu (jako u vlastní opravy)."""
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    _sync()
    _do_repa(g, "navrhy/u1.json", _navrh_z_mobilu(par, "u1", "upravit", {"jmeno": "Joe Biden", "zmeny": {"strana": "Demokraté"}}))
    _sync()
    oid = next(o["id"] for o in Y.nacti_stav()["opravy"].values() if o["typ"] == "upravit")
    st = Y.nacti_stav(); st["stazeno"] = {"Eva Malá": "x"}; Y._uloz_stav(st)
    _do_repa(g, "navrhy/zr2.json", _navrh_z_mobilu(par, "zr2", "zrusit", {"id": oid}))
    Y._sprava_faze("kolegove/popisky-databaze", "main", Y.nastaveni(), lambda *_: None)
    assert Y.nacti_stav().get("stazeno") == {}


def test_prehled_pro_mobil_ma_podoby_jmen(svet):
    g = svet
    S.uloz_osobu("Andrej Babis", {"jmena": {"hu": "Babiš Andrej"}}, cast=["jmena"])
    _sync()
    info = json.loads(g.bloby[g.soubory()["clenove/Lukáš Kaboň/info.json"]])
    osoby = {o["j"]: o for o in info["osoby"]}
    assert osoby["Andrej Babis"]["n"] == {"hu": "Babiš Andrej"} and osoby["Joe Biden"]["n"] == {}
