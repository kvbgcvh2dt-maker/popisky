"""2.0.0: sdílení pro 10–20 kolegů – souběžný zápis nic neztratí, synchronizace bez změn je levná,
změny z práce se nenahrávají častěji než jednou za pár minut."""
import json
import shutil
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, sprava as S, prestupy as PR
from test_19_synchronizace import FalesnyGitHub, gh, _uloz_jako, _nacti_jako, SKLAD  # noqa: F401


def _kolega(jmeno, i):
    N.vytvor_slozky()
    N.nastav_hodnotu("SDILENI_JMENO", jmeno)
    osoba(f"Hráč Číslo{i}", "Hokej", DATA / "obama.jpg")
    Y.synchronizovat(lambda *_: None)


def test_dvanact_kolegu_a_levna_synchronizace(gh):
    shutil.rmtree(SKLAD, ignore_errors=True)
    for i in range(12):
        _kolega(f"Kolega {i:02d}", i)
        _uloz_jako(f"k{i}")
        shutil.rmtree(N.DATABAZE, ignore_errors=True); Y.STAV.unlink(missing_ok=True)
    _nacti_jako("k0")
    Y.synchronizovat(lambda *_: None)                       # stáhne 11 kolegů
    assert len([o for o in S.prehled()["osoby"] if o["jmeno"].startswith("Hráč")]) == 12
    gh.pozadavky.clear()
    r = Y.synchronizovat(lambda *_: None)                   # nic nového: info.json se podle sha nestahují znovu
    assert not r["stazeno_od"] and not r["nahrano"]
    assert len(gh.pozadavky) <= 12, gh.pozadavky


def test_prepsana_data_se_sama_nahraji_znovu(gh):
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    Y.synchronizovat(lambda *_: None)
    # kolega ve stejnou chvíli zapsal strom bez mých souborů (souběžný zápis)
    s = dict(gh.soubory())
    for k in [k for k in s if k.startswith("clenove/Lukáš Kaboň/")]:
        s.pop(k)
    gh.hlava = gh._commit(gh._strom(s), [])
    hl = []
    r = Y.synchronizovat(hl.append)
    assert r["nahrano"] and "clenove/Lukáš Kaboň/info.json" in gh.soubory()
    # starší verze mého info.json (přepsaná) → taky znovu
    s = dict(gh.soubory()); s["clenove/Lukáš Kaboň/info.json"] = gh._blob(b'{"casti":[],"otisk":"stary"}')
    gh.hlava = gh._commit(gh._strom(s), [])
    r = Y.synchronizovat(hl.append)
    assert r["nahrano"] and any("nahraji je znovu" in h for h in hl)


def test_ztraceny_prestup_se_posle_znovu(gh):
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    S.vytvor_klub("HC Domácí"); S.vytvor_klub("HC Hosté")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    Y.synchronizovat(lambda *_: None)                       # první synchronizace s repozitářem
    S.uloz_osobu("Jan Novák", {"jmeno": "Jan Novák", "klub": "HC Hosté", "cislo": ""}, cast=["klub", "cislo"])
    Y.synchronizovat(lambda *_: None)
    assert any(k.startswith("prestupy/") for k in gh.soubory())
    s = {k: v for k, v in gh.soubory().items() if not k.startswith("prestupy/")}
    gh.hlava = gh._commit(gh._strom(s), [])                 # přepsáno souběžným zápisem
    Y.synchronizovat(lambda *_: None)
    assert any(k.startswith("prestupy/") for k in gh.soubory())


def test_zapis_overi_ze_neprepsal_nikdo(gh, monkeypatch):
    """Kolega zapíše hned po mně a můj soubor zmizí → zápis se zopakuje a soubor v repozitáři je."""
    puvodni = Y._pozadavek
    stav = {"n": 0}

    def s_kolegou(metoda, cesta, data=None, raw=False):
        r = puvodni(metoda, cesta, data, raw)
        if metoda == "PATCH" and stav["n"] == 0:
            stav["n"] += 1
            s = {k: v for k, v in gh.soubory().items() if k != "test/moje.json"}
            s["test/kolega.json"] = gh._blob(b"{}")
            gh.hlava = gh._commit(gh._strom(s), [])
        return r
    monkeypatch.setattr(Y, "_pozadavek", s_kolegou)
    p = Y.over_pristup("kolegove/popisky-databaze")
    Y.zapis_do_repa(p["repo"], p["vetev"], {"test/moje.json": b'{"a":1}'}, "test")
    assert "test/moje.json" in gh.soubory() and "test/kolega.json" in gh.soubory()


def test_nahravani_zmen_nejvys_po_peti_minutach():
    import time
    N.nastav_hodnotu("SDILENI_NAHRAT_MINUT", "5")
    s = Y.nacti_stav(); s["posledni_nahrani"] = time.time() - 60; Y._uloz_stav(s)
    assert not Y.lze_nahrat_zmenu()
    s["posledni_nahrani"] = time.time() - 6 * 60; Y._uloz_stav(s)
    assert Y.lze_nahrat_zmenu()


def test_po_zmene_jen_nahrat_a_pauza_pri_limitu(gh):
    import time
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    Y.synchronizovat(lambda *_: None)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    gh.pozadavky.clear()
    pokus_pred = Y.nacti_stav().get("posledni_pokus", 0)
    r = Y.automaticky(lambda *_: None, vynutit=True, jen_nahrat=True)
    assert r["nahrano"] and not r["stazeno_od"]
    assert Y.nacti_stav().get("posledni_pokus", 0) == pokus_pred     # plánované stažení se neodložilo
    assert not any("/git/blobs/" in c and m == "GET" for m, c in gh.pozadavky if "clenove" in c)
    # GitHub omezil požadavky → pauza, během ní se nesynchronizuje
    Y._pauza(20)
    assert Y.v_pauze() and not Y.je_cas() and not Y.lze_nahrat_zmenu()
    s = Y.nacti_stav(); s["pauza_do"] = time.time() - 1; Y._uloz_stav(s)
    assert not Y.v_pauze()
