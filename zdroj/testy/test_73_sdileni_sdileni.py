"""Audit B3: jak se zápisy kolegů doplňují a jak se chyby propisují (3 kolegové: Lukáš=správce, Petr, Eva)."""
import json, shutil, time
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, prestupy as PR
from popisky.databaze import Databaze
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401  (fixture svet: aktivní je Lukáš)


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))


def _fotky(j):
    try:
        return S.fotky_osoby(j)
    except Exception:
        return []


class _Cas:
    """Řízený čas oprav (kdy) – aby šlo nasimulovat pořadí dvou správců."""
    def __init__(self, t):
        self.t = t

    def strftime(self, f, *a):
        return self.t if f == "%Y-%m-%dT%H:%M:%S" else time.strftime(f, *a)

    def __getattr__(self, k):
        return getattr(time, k)


# ---------------------------------------------------------------- 1) špatná fotka tváře + přejmenování
def test_smazana_tvar_se_vrati_po_prejmenovani(svet):
    g = svet
    _spravce(g)
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    _sync()
    _prepni("lukas", "eva"); _sync()
    sl = S._slozka_osoby("Barack Obama")
    shutil.copy(DATA / "biden.jpg", sl / "omyl.jpg")          # Eva omylem přidá Bidena k Obamovi
    _sync()                                                  # … a odjede (offline, balíček s chybou zůstává v repu)
    _prepni("eva", "lukas"); _sync()
    assert len(_fotky("Barack Obama")) == 2
    from popisky.sdileni import _dhash_souboru
    f = next(x for x in _fotky("Barack Obama") if "omyl" in x)
    h = _dhash_souboru(S.cesta_fotky("Barack Obama", f))
    S.smaz_fotku("Barack Obama", f)
    assert O.zaznamenej("smazat_tvar", {"jmeno": "Barack Obama", "dhash": format(h, "x")}) == "oprava"
    _sync()
    # Petr (nový): chybná fotka nepřijde
    _prepni("lukas", "petr"); _sync()
    assert len(_fotky("Barack Obama")) == 1
    # správce teď osobu přejmenuje (např. doplní prostřední iniciálu)
    _prepni("petr", "lukas")
    S.uloz_osobu("Barack Obama", {"jmeno": "Barack H. Obama"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Barack Obama", "na": "Barack H. Obama"})
    _sync(); _sync()
    fot_lukas = len(_fotky("Barack H. Obama"))
    _prepni("lukas", "petr"); _sync(); _sync()
    fot_petr = len(_fotky("Barack H. Obama"))
    print("Lukáš", fot_lukas, "Petr", fot_petr)
    # OČEKÁVÁNÍ: smazaná tvář se nevrátí ani pod novým jménem (Evin starý balíček má fotku pod „Barack Obama“)
    assert fot_lukas == 1 and fot_petr == 1, (fot_lukas, fot_petr)


# ---------------------------------------------------------------- 2) trenér jen v kódech PM (bez čísla)
def test_smazani_trenera_z_kodu(svet):
    g = svet
    _spravce(g)
    S.vytvor_klub("HC Vítkovice")
    S.uloz_osobu(None, {"jmeno": "Jan Trenér", "skupina": "Hokej", "klub": "HC Vítkovice", "popis": "trenér"})
    assert "jan trenér" in Databaze().osoby
    _sync()
    S.smaz_osoby(["Jan Trenér"])
    assert O.zaznamenej("smazat_osobu", {"jmeno": "Jan Trenér"}) == "oprava"
    po_smazani = "jan trenér" in Databaze().osoby
    _sync()
    hist = O.prehled()["historie"]
    zruseno = any(h["typ"] == "zrusit" for h in hist)
    print("po smazání v DB:", po_smazani, "smazání samo zrušeno:", zruseno, [h["popis"] for h in hist])
    assert not po_smazani, "trenér (jen v kódech PM) po smazání v databázi zůstal"
    assert not zruseno, "smazání se při synchronizaci samo zrušilo (znovu_zalozene)"


def test_prejmenovani_trenera_vrati_stare_jmeno_z_kodu_kolegy(svet):
    g = svet
    _spravce(g)
    S.vytvor_klub("HC Vítkovice")
    S.uloz_osobu(None, {"jmeno": "Jan Trenér", "skupina": "Hokej", "klub": "HC Vítkovice", "popis": "trenér"})
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "jan trenér" in Databaze().osoby
    S.uloz_osobu(None, {"jmeno": "Petr Hráč", "skupina": "Hokej", "klub": "HC Vítkovice", "cislo": "9"})
    _sync()                                                  # Evin balíček obsahuje kody.json s „Jan Trenér“
    _prepni("eva", "lukas")
    S.uloz_osobu("Jan Trenér", {"jmeno": "Jan Trenér st."}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Jan Trenér", "na": "Jan Trenér st."})
    _sync(); _sync()
    osoby = set(Databaze().osoby)
    print(sorted(osoby))
    assert "jan trenér" not in osoby, "staré jméno se vrátilo z kódů PM kolegy"


# ---------------------------------------------------------------- 3) dva správci přejmenují naráz
def _dva_spravci(g):
    _spravce(g); _sync()
    _prepni("lukas", "petr"); _sync()
    O.do_fronty("zadosti/Petr Novák.json", SP.zadost("Petr Novák")); _sync()
    _prepni("petr", "lukas"); _sync()
    z = Y.nacti_stav()["zadosti"]["Petr Novák"]
    O.do_fronty(SP.SOUBOR_REPO, SP.pridat("Petr Novák", z["klic"]))
    O.do_fronty("zadosti/Petr Novák.json", None)
    _sync()
    _prepni("lukas", "petr"); _sync()
    assert SP.jsem_spravce()
    _prepni("petr", "lukas")


def test_soubezne_prejmenovani_dvou_spravcu(svet, monkeypatch):
    g = svet
    _dva_spravci(g)
    # Lukáš (offline) přejmenuje Bidena na „Joseph Biden“ v 10:00
    # časy relativně k dnešku: podpis správce starší, než byl správcem přidán (víc než den), neplatí (oprava B6)
    t1 = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 7200))
    t2 = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 6900))
    monkeypatch.setattr(O, "time", _Cas(t1))
    S.uloz_osobu("Joe Biden", {"jmeno": "Joseph Biden"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joseph Biden"})
    _prepni("lukas", "petr")
    # Petr (offline) v 10:05 na „Joe R. Biden“
    monkeypatch.setattr(O, "time", _Cas(t2))
    S.uloz_osobu("Joe Biden", {"jmeno": "Joe R. Biden"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joe R. Biden"})
    monkeypatch.setattr(O, "time", time)
    _sync()
    _prepni("petr", "lukas"); _sync(); _sync()
    luk = sorted(j for j in _lide() if "Biden" in j)
    _prepni("lukas", "petr"); _sync(); _sync()
    pet = sorted(j for j in _lide() if "Biden" in j)
    _prepni("petr", "eva"); _sync(); _sync()
    eva = sorted(j for j in _lide() if "Biden" in j)
    print("Lukáš", luk, "Petr", pet, "Eva", eva)
    assert luk == pet == eva and len(eva) == 1, (luk, pet, eva)


# ---------------------------------------------------------------- 4) ztracený návrh (souběžný zápis ho přepsal)
def test_navrh_ztraceny_v_repu_se_tise_zapomene(svet):
    g = svet
    _spravce(g); _sync()
    _prepni("lukas", "petr"); _sync()
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}) == "navrh"
    _sync()
    assert any(k.startswith("navrhy/") for k in g.soubory())
    # souběžný zápis jiného kolegy (force-push stromu bez návrhu) – simulace
    s = {k: v for k, v in g.soubory().items() if not k.startswith("navrhy/")}
    g.hlava = g._commit(g._strom(s), [])
    _sync(); _sync()
    v_repu = any(k.startswith("navrhy/") for k in g.soubory())
    moje = Y.nacti_stav().get("moje_navrhy", {})
    lide = _lide()
    print("v repu:", v_repu, "moje návrhy:", len(moje), "lidé:", sorted(lide))
    assert v_repu or moje, "ztracený návrh se neodeslal znovu a tiše se zapomněl"
    assert "Andrej Babis" not in lide, "u navrhovatele se vrátilo staré jméno (duplicita)"


# ---------------------------------------------------------------- 5) vrácení sloučení
def test_vraceni_slouceni(svet):
    g = svet
    _spravce(g); _sync()
    _prepni("lukas", "eva"); _sync()
    osoba("Babiš Andrej", "Politici", DATA / "obama2.jpg")       # Eva založí stejnou osobu obráceně
    _sync()
    _prepni("eva", "petr"); _sync()
    assert {"Babiš Andrej", "Andrej Babis"} <= _lide()
    _prepni("petr", "lukas"); _sync()
    S.slouc_osoby("Babiš Andrej", "Andrej Babis")
    O.zaznamenej("sloucit", {"z": "Babiš Andrej", "do": "Andrej Babis"})
    _sync()
    for a, b in (("lukas", "eva"), ("eva", "petr")):
        _prepni(a, b); _sync(); _sync()
        assert "Babiš Andrej" not in _lide() and len(_fotky("Andrej Babis")) == 2, b
    # Eva po sloučení zapíše do Kontroly fotku pod starým jménem (osobu si založí znovu)
    _prepni("petr", "eva")
    osoba("Babiš Andrej", "Politici", DATA / "obama_small.jpg")
    _sync(); _sync()
    eva_po = sorted(j for j in _lide() if "Babi" in j)
    hist = [h["typ"] for h in O.prehled()["historie"]]
    _prepni("eva", "petr"); _sync(); _sync()
    petr_po = sorted(j for j in _lide() if "Babi" in j)
    print("Eva", eva_po, "Petr", petr_po, "historie Evy", hist)
    # vrácení sloučení správcem
    _prepni("petr", "lukas"); _sync()
    oid = next(h["id"] for h in O.prehled()["historie"] if h["typ"] == "sloucit")
    # B6: sloučení je poctivě NEVRATNÉ (u kolegů už je provedené, „vrácení“ by nic nerozdělilo) – vrat odmítne
    assert next(h for h in O.prehled()["historie"] if h["id"] == oid)["nevratna"]
    with pytest.raises(SP.ChybaSpravcu):
        O.vrat(oid)
    assert petr_po == ["Andrej Babis"], ("fotka pod starým jménem po sloučení", petr_po)


def test_vraceni_slouceni_bez_dat_u_kolegu(svet):
    g = svet
    _spravce(g); _sync()
    _prepni("lukas", "eva"); osoba("Babiš Andrej", "Politici", DATA / "obama2.jpg"); _sync()
    _prepni("eva", "lukas"); _sync()
    S.slouc_osoby("Babiš Andrej", "Andrej Babis"); O.zaznamenej("sloucit", {"z": "Babiš Andrej", "do": "Andrej Babis"}); _sync()
    _prepni("lukas", "eva"); _sync(); _sync()                # Eva sloučí u sebe a nahraje balíček už bez „Babiš Andrej“
    _prepni("eva", "lukas")
    oid = next(h["id"] for h in O.prehled()["historie"] if h["typ"] == "sloucit")
    # Audit: „Vrátit“ sloučení nic nevrátilo (data jsou u všech už sloučená). Oprava B6: sloučení je označené
    # jako nevratné a vrácení se odmítne s vysvětlením (rozdělení osoby by bylo rizikové – fotky, naučené tváře
    # i soupisky jsou u všech už spojené). Nic se tedy tiše „nevrací naoko“.
    with pytest.raises(SP.ChybaSpravcu):
        O.vrat(oid)
    assert not any(h["typ"] == "zrusit" for h in O.prehled()["historie"])
    _sync(); _sync()
    _prepni("lukas", "petr"); _sync(); _sync()
    pet = sorted(j for j in _lide() if "Babi" in j)
    assert pet == ["Andrej Babis"], pet


def test_uceni_offline_pod_starym_jmenem(svet):
    from test_73_sdileni_naucene import _nauc, _vyrez, _stav_naucenych
    g = svet
    _spravce(g); _sync()
    _prepni("lukas", "eva"); _sync()
    _nauc("Andrej Babis", _vyrez("obama.jpg"))                # Eva offline učí pod starým jménem
    _prepni("eva", "lukas")
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}); _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    eva = (sorted(j for j in _lide() if "Babi" in j), _stav_naucenych("Andrej Babiš"))
    _prepni("eva", "petr"); _sync(); _sync()
    pet = (sorted(j for j in _lide() if "Babi" in j), _stav_naucenych("Andrej Babiš"))
    print("Eva", eva, "Petr", pet)
    assert eva == pet == (["Andrej Babiš"], (1, 1))
