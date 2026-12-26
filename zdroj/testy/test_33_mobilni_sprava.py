"""1.8.0: správa sdílené databáze z mobilu – návrhy podepsané párovacím klíčem, které Mac správce
sám podepíše a rozešle; nový typ opravy „upravit“ (strana, skupina, funkce v jazycích)."""
import base64, hashlib, hmac, json, time
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, mobil as M
from popisky.databaze import cti_info
from test_26_spravci_opravy import svet, _prepni, _sync, _lide   # noqa: F401  (přípravek)


def _do_repa(g, cesta, obj):
    soubory = dict(g.soubory())
    soubory[cesta] = g._blob(json.dumps(obj, ensure_ascii=False).encode())
    g.hlava = g._commit(g._strom(soubory), [g.hlava])


def _parovani(odkaz):
    p = odkaz.split("#p=", 1)[1]
    return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


def _navrh_z_mobilu(par, nid, typ, data, podpis_klic=None, kdy=None):
    obsah = json.dumps({"id": nid, "typ": typ, "data": data, "kdo": par["j"], "kdy": kdy or time.strftime("%Y-%m-%dT%H:%M:%S")}, ensure_ascii=False)
    tajne = podpis_klic or base64.urlsafe_b64decode(par["k"] + "=" * (-len(par["k"]) % 4))
    mac = base64.b64encode(hmac.new(tajne, obsah.encode(), hashlib.sha256).digest()).decode()
    return {**json.loads(obsah), "mobil": {"obsah": obsah, "hmac": mac}}


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    _sync()


def test_platnost_upravy():
    ok = lambda z: O._platna_data("upravit", {"jmeno": "Jan Novák", "zmeny": z})
    assert ok({"strana": "ANO"}) and ok({"popisy": {"en": "Mayor", "cs": ""}}) and ok({"skupina": "Politici"})
    assert not ok({}) and not ok({"heslo": "x"}) and not ok({"popisy": {"de": "Bürgermeister"}}) and not ok({"strana": 5})


def test_uprava_udaju_pro_vsechny(svet):
    g = svet
    _spravce(g)
    _prepni("lukas", "petr"); _sync()
    assert "Joe Biden" in _lide()
    _prepni("petr", "lukas")
    S.uloz_osobu("Joe Biden", {"strana": "Demokraté", "popisy": {"en": "US President", "cs": "prezident USA"}},
                 cast=["strana", "popisy"])
    assert O.zaznamenej("upravit", {"jmeno": "Joe Biden", "zmeny": {"strana": "Demokraté",
                        "popisy": {"en": "US President", "cs": "prezident USA"}}}) == "oprava"
    _sync()
    _prepni("lukas", "petr"); _sync()
    info = cti_info(S._slozka_osoby("Joe Biden"))
    assert info["strana"] == "Demokraté" and info["popisy"] == {"en": "US President", "cs": "prezident USA"}


def test_mobil_navrh_se_sam_podepise_a_rozesle(svet):
    g = svet
    _spravce(g)
    assert not M.propojeno()
    r = M.propojit()
    assert r["propojeno"] and r["qr"].startswith("<svg") and r["odkaz"].startswith(M.ADRESA + "#p=")
    par = _parovani(r["odkaz"])
    assert par["r"] == "kolegove/popisky-databaze" and par["t"].startswith("github_pat_") and par["j"] == "Lukáš Kaboň (mobil)"
    # mobil navrhne přejmenování a úpravu strany
    _do_repa(g, "navrhy/m1.json", _navrh_z_mobilu(par, "m1", "prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}))
    _do_repa(g, "navrhy/m2.json", _navrh_z_mobilu(par, "m2", "upravit", {"jmeno": "Joe Biden", "zmeny": {"strana": "Demokraté"}}))
    hlaseni = []
    Y.synchronizovat(hlaseni.append, vynutit=True)
    assert any("Oprava z mobilu" in h for h in hlaseni)
    assert "Andrej Babiš" in _lide() and "Andrej Babis" not in _lide()
    assert cti_info(S._slozka_osoby("Joe Biden"))["strana"] == "Demokraté"
    soubory = g.soubory()
    assert not any(k.startswith("navrhy/") for k in soubory)                 # návrhy uklizené
    opravy = [json.loads(g.bloby[s]) for k, s in soubory.items() if k.startswith("opravy/")]
    assert {o["typ"] for o in opravy} == {"prejmenovat", "upravit"} and all(SP.podpis_plati(o) for o in opravy)
    assert all(o["navrhl"] == "Lukáš Kaboň (mobil)" for o in opravy)
    # kolega opravu dostane
    _prepni("lukas", "petr"); _sync()
    assert "Andrej Babiš" in _lide() and cti_info(S._slozka_osoby("Joe Biden"))["strana"] == "Demokraté"
    _prepni("petr", "lukas")
    # zopakovaný (zkopírovaný) starý návrh se znovu neprovede
    _do_repa(g, "navrhy/m1.json", _navrh_z_mobilu(par, "m1", "prejmenovat", {"z": "Andrej Babiš", "na": "Andrej Babis"}))
    _sync()
    assert "Andrej Babiš" in _lide()


def test_podvrzeny_nebo_odpojeny_mobil(svet):
    g = svet
    _spravce(g)
    par = _parovani(M.propojit()["odkaz"])
    _do_repa(g, "navrhy/x1.json", _navrh_z_mobilu(par, "x1", "smazat_osobu", {"jmeno": "Joe Biden"}, podpis_klic=b"spatny" * 6))
    _sync()
    assert "Joe Biden" in _lide() and "x1" in Y.nacti_stav()["navrhy"]           # jen obyčejný návrh ke schválení
    M.odpojit()
    _do_repa(g, "navrhy/x2.json", _navrh_z_mobilu(par, "x2", "smazat_osobu", {"jmeno": "Joe Biden"}))
    _sync()
    assert "Joe Biden" in _lide() and "x2" in Y.nacti_stav()["navrhy"]


def test_propojit_smi_jen_spravce(svet):
    with pytest.raises(M.ChybaMobilu):
        M.propojit()


def test_prehled_v_info_json_ma_udaje(svet):
    g = svet
    S.uloz_osobu("Joe Biden", {"strana": "Demokraté", "popisy": {"en": "US President"}}, cast=["strana", "popisy"])
    _sync()
    info = json.loads(g.bloby[g.soubory()["clenove/Lukáš Kaboň/info.json"]])
    biden = next(o for o in info["osoby"] if o["j"] == "Joe Biden")
    assert biden["t"] == "Demokraté" and biden["p"] == {"en": "US President"}
    # starší info.json (bez údajů) se nahraje znovu, i když se databáze nezměnila
    st = Y.nacti_stav(); st["info_format"] = 1; Y._uloz_sync_cast(st)
    pocet = len(g.pozadavky)
    _sync()
    assert any(m == "PATCH" for m, _c in g.pozadavky[pocet:])


def test_oprava_neznameho_typu_se_po_aktualizaci_zkusi_znovu(svet):
    st = Y.nacti_stav(); st["opravy_neplatne"] = ["abc"]; st.pop("znam_typy", None); Y._uloz_stav(st)
    with Y.STAV_ZAMEK:
        O.zpracuj_z_repa([])
    assert Y.nacti_stav()["opravy_neplatne"] == [] and Y.nacti_stav()["znam_typy"] == O.ZNAME_TYPY   # audit 7 P: i nová pole úprav
