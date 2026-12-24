"""Audit 2 A (23. 12. 2026): zkratky klubů pro PM, import kódů, kódy v popiscích."""
import json
import urllib.request
import pytest
from conftest import N, hlavicky_aplikace
from popisky import sprava as S, pm, server
from popisky.databaze import Databaze
from popisky.kody import import_kodu, nacti as nacti_kody, najdi_v_textu


@pytest.fixture
def api():
    srv, port = server.spust_server(0)

    def volej(cesta, data=None, chyba_ok=False):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())
        try:
            return json.loads(urllib.request.urlopen(req).read())
        except urllib.error.HTTPError as e:
            if chyba_ok:
                return json.loads(e.read())
            raise
    yield volej
    srv.shutdown()


def _o(j):
    return Databaze().osoby.get(N.normalizuj(j))


def test_zkratka_jen_pismena(api):
    """Zkratka s číslicí (V1 + 7 = V17 – kód jiného hráče), mezerou nebo tabulátorem rozbije kódy i soubor pro PM."""
    import_kodu("V7\tJan Prvni\tHC Domaci\nV17\tPetr Druhy\tHC Domaci", "k.txt")
    r = api("/api/sprava", {"op": "zkratka_klubu", "klub": "HC Domaci", "zkratka": " V1\t"})
    assert r["zkratka"] == "V" and pm.nacti_zkratky()["HC Domaci"] == "V"
    assert _o("Jan Prvni").kod == "V7" and _o("Petr Druhy").kod == "V17"
    r = api("/api/sprava", {"op": "zkratka_klubu", "klub": "Neexistuje", "zkratka": "X"}, chyba_ok=True)
    assert "chyba" in r and "Neexistuje" not in pm.nacti_zkratky()
    pm.obnov_cr()
    txt = (pm.CR_SLOZKA / "Kluby" / "HC Domaci – code replacements.txt").read_text(encoding="utf-8")
    assert all(len(r.split("\t")) == 3 for r in txt.splitlines() if r and not r.startswith("//")), txt


def test_import_cr_obsazene_cislo_hrac_zustane_v_klubu():
    """Import CR dá číslo 10 jinému hráči – dosavadní hráč s číslem 10 (přidaný v aplikaci, není v kódech PM)
    nesmí z klubu tiše zmizet; zůstane v klubu bez čísla (stejně jako při sloučení klubů)."""
    S.vytvor_klub("HC Domaci", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Jan Prvni", "skupina": "Hokej", "klub": "HC Domaci", "cislo": "10"})
    assert _o("Jan Prvni").klub == "HC Domaci"
    import_kodu("V10\tPetr Novy\tHC Domaci", "k.txt")
    assert _o("Petr Novy").cislo == "10"
    o = _o("Jan Prvni")
    assert o.klub == "HC Domaci" and not o.cislo, (o.klub, o.cislo)


def test_kody_v_textu_tym_akce_jinym_zapisem():
    """Tým akce uložený starším zápisem názvu (bez diakritiky / jiná velikost) – kódy klubu v popisku musí platit."""
    import_kodu("V10\tJan Prvni\tHC Domácí", "k.txt")
    db = Databaze()
    assert najdi_v_textu("Střílí V10.", db, {"HC domaci"}) == [N.normalizuj("Jan Prvni")]


def test_aktualni_zapas_tym_jinym_zapisem():
    """„_Aktuální zápas“: tým akce uložený starším zápisem názvu musí v souboru pro PM být (dřív soubor chyběl)."""
    import_kodu("V10\tJan Prvni\tHC Domácí", "k.txt")
    from conftest import akce
    akce("Zapas", tymy=[("HC domaci", "")])
    pm.obnov_cr()
    p = pm.CR_SLOZKA / f"{pm.AKTUALNI_ZAPAS} – code replacements.txt"
    assert p.exists() and "V10\tJan Prvni" in p.read_text(encoding="utf-8")
