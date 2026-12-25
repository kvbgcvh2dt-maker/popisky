"""Audit 8 S (24. 12. 2026): spuštění s poškozeným nastaveni.txt a JSON soubory – program nesmí spadnout
ani poškozený soubor přepsat prázdným bez zálohy."""
import json, urllib.request, urllib.error
import pytest
from conftest import N, hlavicky_aplikace
from popisky import server, aktualizace as A, pm, kody


@pytest.fixture
def api():
    srv, port = server.spust_server(0)

    def get(c):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{c}", headers=hlavicky_aplikace(False))
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    yield get
    srv.shutdown()


def test_nastaveni_v_jinem_kodovani(api):
    """nastaveni.txt uložený v TextEditu jako Windows-1250 (nebo s BOM): dřív nešlo otevřít žádné okno."""
    N.NASTAVENI_SOUBOR.write_bytes("JAZYK = cs\nMOJE_AUTOR = Fotograf Žluťoučký\n".encode("cp1250"))
    assert N.nacti_nastaveni()["MOJE_AUTOR"] == "Fotograf Žluťoučký"
    for c in ("/api/stav", "/api/aktualizace", "/api/databaze", "/api/sdileni"):
        assert api(c) == 200, c
    N.nastav_hodnotu("JAZYK", "en")                      # zápis soubor převede na UTF-8 a nic neztratí
    assert "Fotograf Žluťoučký" in N.NASTAVENI_SOUBOR.read_text(encoding="utf-8")
    N.NASTAVENI_SOUBOR.write_bytes("\ufeffJAZYK = en\n".encode("utf-8"))
    assert N.nacti_nastaveni()["JAZYK"] == "en"


@pytest.mark.parametrize("vadny", [b"[1, 2]", b"null", b'"text"'])
def test_json_jineho_typu_neshodi_okno(api, vadny):
    A.STAV.parent.mkdir(parents=True, exist_ok=True)
    A.STAV.write_bytes(vadny)
    (N.SOUPISKY / ".zkratky.json").write_bytes(vadny)
    for c in ("/api/stav", "/api/aktualizace", "/api/prehled", "/api/databaze", "/api/kontrola/seznam"):
        assert api(c) == 200, c


def test_poskozene_kody_a_zkratky_zustanou_vedle():
    """Uříznutý soubor kódů PM / zkratek: program pokračuje s prázdným, ale původní obsah se uloží vedle –
    další zápis by ho jinak přepsal a nedal by se ani ručně zachránit."""
    for p, obsah in ((kody.SOUBOR, b'{"HC Test": {"pripona": "", "osoby": [{"jmeno": "Jan'),
                     (N.SOUPISKY / ".zkratky.json", b'{"HC Test": "HCT", "HC')):
        p.write_bytes(obsah)
    assert kody.nacti() == {} and pm.nacti_zkratky() == {}
    pm.uloz_zkratky({"HC Jiný": "HCJ"})
    assert (N.SOUPISKY / ".zkratky.json.poskozeny").read_bytes() == b'{"HC Test": "HCT", "HC'
    assert kody.SOUBOR.with_name(kody.SOUBOR.name + ".poskozeny").exists()
