"""2.9.5 – „Uložit soubor pro Photo Mechanic“: okno pro výběr místa začíná na Ploše, do složky programu se nic samo neukládá."""
import json, sys, types, urllib.error, urllib.request

import pytest
from conftest import N, hlavicky_aplikace
from popisky import server

TYMY = [{"klub": "HC Testlit", "predpona": "L", "pripona": "z Testlitu", "lide": [
    {"kod": "L42", "cislo": "42", "jmeno": "Matej Tomek", "post": "brankář", "zahrnout": True}]}]
NAZEV = "HC Testlit – code replacements.txt"


class Okno:
    def __init__(self, vrati):
        self.vrati, self.volani = vrati, []

    def create_file_dialog(self, typ, directory="", save_filename=""):
        self.volani.append((typ, directory, save_filename))
        if isinstance(self.vrati, Exception):
            raise self.vrati
        return self.vrati


@pytest.fixture
def api(monkeypatch, tmp_path):
    plocha = tmp_path / "Desktop"; plocha.mkdir()
    monkeypatch.setattr(server.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(FileDialog=types.SimpleNamespace(SAVE=30, FOLDER=20)))
    srv, port = server.spust_server(0)

    def volej(cesta, data):
        rq = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())
        try:
            return json.loads(urllib.request.urlopen(rq).read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
    volej.plocha = plocha
    volej.okno = lambda vrati: monkeypatch.setitem(server.OKNO, "window", Okno(vrati)) or server.OKNO["window"]
    yield volej
    srv.shutdown()


def _v_programu():
    return [f for f in N.KOREN.rglob(NAZEV) if "Code replacements" not in f.parts]


def test_okno_zacina_na_plose_a_ulozi_kam_uzivatel_vybral(api, tmp_path):
    cil = tmp_path / "Zápasy"; cil.mkdir()
    for vrati in (str(cil / "kody.txt"), (str(cil / "kody2.txt"),)):          # macOS vrací text, jinde n-tice
        o = api.okno(vrati)
        k = api("/api/zapis/kam", {"tymy": TYMY})
        assert o.volani == [(30, str(api.plocha), NAZEV)]
        r = api("/api/zapis/uloz", {"tymy": TYMY, "kam": k["kam"]})
        assert r["slozka"] == "Zápasy" and not r["plocha"]
    assert {f.name for f in cil.iterdir()} == {"kody.txt", "kody2.txt"}
    assert (cil / "kody.txt").read_text(encoding="utf-8") == "L42\tbrankář Matej Tomek z Testlitu\n"
    assert not _v_programu() and not list(api.plocha.iterdir())


def test_zruseni_okna_nic_neulozi(api):
    api.okno(None)
    assert api("/api/zapis/kam", {"tymy": TYMY}) == {"kam": ""}
    for kam in ("", None, "cokoli", "/etc/x"):                                   # bez vybraného místa se nezapisuje nikam
        assert "chyba" in api("/api/zapis/uloz", {"tymy": TYMY, "kam": kam})
    assert not _v_programu() and not list(api.plocha.iterdir())


def test_chyba_v_tabulce_se_rekne_driv_nez_vyskoci_okno(api):
    o = api.okno("x")
    dva = [dict(TYMY[0], lide=TYMY[0]["lide"] + [dict(TYMY[0]["lide"][0], jmeno="Jiný Člověk")])]
    assert "L42" in api("/api/zapis/kam", {"tymy": dva})["chyba"] and "chyba" in api("/api/zapis/kam", {"tymy": "x"})
    assert not o.volani


def test_bez_pripony_a_bez_okna_se_nic_neprepise(api):
    (api.plocha / "kody.txt").write_text("cizí")
    api.okno(str(api.plocha / "kody"))
    api("/api/zapis/uloz", {"tymy": TYMY, "kam": api("/api/zapis/kam", {"tymy": TYMY})["kam"]})
    assert (api.plocha / "kody.txt").read_text() == "cizí" and (api.plocha / "kody 2.txt").exists()
    for okno in (None, RuntimeError("okno")):                                    # prohlížeč / okno selhalo → Plocha
        if okno is None:
            server.OKNO["window"] = None
        else:
            api.okno(okno)
        r = api("/api/zapis/uloz", {"tymy": TYMY, "kam": api("/api/zapis/kam", {"tymy": TYMY})["kam"]})
        assert r["plocha"]
    assert {f.name for f in api.plocha.iterdir()} == {"kody.txt", "kody 2.txt", NAZEV, NAZEV.replace(".txt", " 2.txt")}


def test_nejde_zapsat_srozumitelna_chyba_a_nahrani_soubor_neuklada(api, tmp_path):
    api.okno(str(tmp_path / "neni" / "kody.txt"))
    r = api("/api/zapis/uloz", {"tymy": TYMY, "kam": api("/api/zapis/kam", {"tymy": TYMY})["kam"]})
    assert "Vyber jiné místo" in r["chyba"]
    r = api("/api/zapis/uloz", {"tymy": TYMY, "nahrat": True})
    assert r["import"] and "soubor" not in r
    assert not _v_programu() and not list(api.plocha.iterdir())
