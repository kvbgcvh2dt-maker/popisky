"""Sdílení – útoky přes data od kolegů a podvrhy v repozitáři (audit B2). Dřív testy dokazovaly, že útok funguje
(zz_b2_data.py, zz_b2_opravy.py); po opravě B6 ověřují, že útok NEFUNGUJE."""
import base64, json, shutil, time, zipfile
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S
from test_26_spravci_opravy import svet, _sync, _prepni, _lide  # noqa: F401


# ------------------------------------------------------------------ otrava naučených otisků (naucene.json)
def _otisky_fotky(jmeno_docasne, foto):
    from popisky.databaze import Databaze
    from popisky.tvare import TvarovyModel
    d = osoba(jmeno_docasne, "Docasne", foto)
    ref, _p = Databaze().reference_embeddingy(TvarovyModel(), lambda *_: None)
    shutil.rmtree(d.parent)
    return ref[N.normalizuj(jmeno_docasne)][0]


def _balicek(cesta, naucene, osoby=(), model=None):
    from popisky.sdileni import FORMAT, VERZE, _model_id
    with zipfile.ZipFile(cesta, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "verze": VERZE, "model": model or _model_id()}))
        for skup, jm in osoby:
            z.writestr(f"tvare/{skup}/{jm}/osoba.txt", "")
        z.writestr("naucene.json", json.dumps(naucene))
    return cesta


def _b64(v):
    return base64.b64encode(np.asarray(v, np.float32).tobytes()).decode()


def _rozpoznej(q):
    from popisky.zpracovani import Popisovac
    a = akce("t", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.rozpoznej_tvar(q)
    finally:
        p.zavri()


def test_otisky_z_naucene_json_se_neprijimaji_ani_nesiri(tmp_path):
    """Kolega pošle do naucene.json otisky Obamovy tváře pod jménem Joe Biden (neviditelný „magnet“)."""
    from popisky.sdileni import sloucit, export_databaze
    from popisky.opravy import filtr
    q = _otisky_fotky("Dotaz Obama", DATA / "obama2.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert _rozpoznej(q)[0] == "barack obama"
    rng = np.random.default_rng(1)
    jed = [_b64((q + rng.normal(0, 0.03, q.shape)) / np.linalg.norm(q)) for _ in range(5)]
    prevod, zahodit = filtr()
    sloucit(_balicek(tmp_path / "zly.zip", {"Joe Biden": {"plus": jed, "minus": []}}),
            provest=True, prevod=prevod, zahodit_tvar=zahodit)
    assert _rozpoznej(q)[0] == "barack obama"                       # otrava nefunguje
    cil, _pocty = export_databaze(cil_slozka=tmp_path / "ven", nazev="db.zip")
    assert json.loads(zipfile.ZipFile(cil).read("naucene.json")) == {}   # a surové otisky se dál nešíří


def test_minus_otisk_od_kolegy_nevypne_rozpoznani(tmp_path):
    from popisky.sdileni import sloucit
    q = _otisky_fotky("Dotaz Obama", DATA / "obama2.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    sloucit(_balicek(tmp_path / "zly.zip", {"Barack Obama": {"plus": [], "minus": [_b64(q)]}}), provest=True)
    assert _rozpoznej(q)[0] == "barack obama"


def test_otisk_jine_dimenze_neshodi_rozpoznavani(tmp_path):
    from popisky.sdileni import sloucit
    from popisky.databaze import nacti_naucene, uloz_naucene
    q = _otisky_fotky("Dotaz Obama", DATA / "obama2.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    sloucit(_balicek(tmp_path / "zly.zip", {"Joe Biden": {"plus": [_b64(np.ones(64))], "minus": []}}), provest=True)
    assert _rozpoznej(q)[0] == "barack obama"
    # i kdyby se otisk jiné délky do galerie dostal jinudy (poškozený soubor), načtení ho zahodí
    g = nacti_naucene()
    g["barack obama"] = {"jmeno": "Barack Obama", "plus": [np.asarray(q, np.float32)] * 2, "minus": []}
    g["joe biden"] = {"jmeno": "Joe Biden", "plus": [np.ones(64, np.float32) / 8], "minus": []}
    uloz_naucene(g)
    g = nacti_naucene()
    assert {len(e) for z in g.values() for e in z["plus"]} == {len(q)}
    _rozpoznej(q)                                                     # nespadne


def test_obri_fotka_od_kolegy_se_zmensi(tmp_path):
    import cv2
    from popisky.sdileni import sloucit, FORMAT, VERZE, _model_id
    img = cv2.resize(cv2.imread(str(DATA / "obama.jpg")), (3200, 2400))
    ok, buf = cv2.imencode(".png", img)
    b = tmp_path / "velka.zip"
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "verze": VERZE, "model": _model_id()}))
        z.writestr("tvare/Politici/Velka Fotka/0.jpg", buf.tobytes())
    sloucit(b, provest=True)
    f = next((N.TVARE / "Politici" / "Velka Fotka").glob("*.jpg"))
    h, w = cv2.imread(str(f)).shape[:2]
    assert max(h, w) <= 1600 and f.read_bytes()[:3] == b"\xff\xd8\xff"


# ------------------------------------------------------------------ přestupy
def test_prestup_z_budoucnosti_se_neprijme():
    from popisky import prestupy as PR
    S.vytvor_klub("HC Domácí")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    assert PR.prijmi([{"id": "abcdef0123456789", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "",
                       "kdo": "Někdo", "kdy": "2099-12-31T23:59:59"}]) == 0
    PR.proved_vse()
    csv, kody = PR._kluby_osoby("Jan Novák")
    assert set(csv) | set(kody) == {"HC Domácí"}


def test_vraceni_prestupu_spravcem_prebije_podvrh_blizko_budoucnosti(svet):
    """Podvrh s datem pár hodin dopředu (projde kontrolou budoucnosti) – podepsané vrácení správcem má přednost."""
    from popisky import prestupy as PR
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(svet.pem, "Lukáš"))
    S.vytvor_klub("HC Domácí")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    kdy = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 6 * 3600))
    assert PR.prijmi([{"id": "abcdef0123456789", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "",
                       "kdo": "Lukáš", "kdy": kdy}]) == 1
    PR.proved_vse()
    kluby = lambda: set(PR._kluby_osoby("Jan Novák")[0]) | set(PR._kluby_osoby("Jan Novák")[1])
    assert kluby() == set()
    PR.vrat("abcdef0123456789")
    PR.proved_vse()
    assert kluby() == {"HC Domácí"}, "podepsané vrácení správcem musí platit"
    # nástroj správce: vrátit všechny přestupy od kolegy
    PR.prijmi([{"id": "abcdef0123456780", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "",
                "kdo": "Zlý Kolega", "kdy": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 2 * 86400 - 60))}])
    assert PR.zrus_od(kdo="Lukáš") >= 0


def test_rucni_import_respektuje_opravy_spravcu(tmp_path):
    from popisky import server
    from popisky.sdileni import FORMAT, VERZE, _model_id
    from popisky.opravy import znovu_zalozene
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["opravy"] = {"o1": {"id": "o1", "typ": "smazat_osobu", "data": {"jmeno": "Zly Clovek"},
                              "kdy": "2026-12-01T10:00:00"}}
        Y._uloz_stav(s)
    b = tmp_path / "kolega.zip"
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "verze": VERZE, "model": _model_id()}))
        z.write(DATA / "obama.jpg", "tvare/Politici/Zly Clovek/0.jpg")
    import http.client
    from conftest import hlavicky_aplikace
    srv, port = server.spust_server(0)
    try:
        N.MEZIPAMET.mkdir(parents=True, exist_ok=True)
        shutil.copy(b, N.MEZIPAMET / "import_databaze.zip")
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        c.request("POST", "/api/db_sloucit", body="{}", headers={"Host": f"127.0.0.1:{port}", **hlavicky_aplikace()})
        odp = json.loads(c.getresponse().read())
    finally:
        srv.shutdown()
    assert "Zly Clovek" not in odp.get("nove_osoby", []), odp
    assert znovu_zalozene() == []


# ------------------------------------------------------------------ podvrhy v repozitáři
def _prepis_v_repu(g, cesta, obsah: bytes):
    soubory = dict(g.soubory())
    soubory[cesta] = g._blob(obsah)
    g.hlava = g._commit(g._strom(soubory), [])


def test_podvrh_se_stejnym_id_nezablokuje_podepsanou_opravu(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" in _lide()
    _prepni("eva", "lukas")
    S.smaz_osoby(["Joe Biden"]); assert O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}) == "oprava"
    _sync()
    cesta = next(k for k in g.soubory() if k.startswith("opravy/"))
    oid = cesta.rsplit("-", 1)[-1][:-5]
    _prepis_v_repu(g, cesta, json.dumps({"id": oid, "typ": "smazat_osobu", "data": {"jmeno": "x"}}).encode())
    _prepni("lukas", "eva"); _sync(); _sync()
    assert oid not in Y.nacti_stav().get("opravy_neplatne", [])        # neplatné se evidují podle obsahu, ne id
    assert "Joe Biden" in _lide()
    _prepni("eva", "lukas"); _sync()                                    # samooprava správce: obsah nesedí → pošle znovu
    assert json.loads(g.bloby[g.soubory()[cesta]]).get("podpis")
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "Joe Biden" not in _lide(), "podepsaná oprava se nakonec provedla"


def test_nepodepsany_seznam_spravcu_nezahodi_moji_cekajici_zmenu(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    _sync()
    novy = SP.pridat("Petr", SP._b64(__import__("os").urandom(32)))
    O.do_fronty(SP.SOUBOR_REPO, novy)
    _prepis_v_repu(g, SP.SOUBOR_REPO, json.dumps({"verze": 10 ** 9, "spravci": [], "podpis": "x"}).encode())
    _sync()
    vzdal = json.loads(g.bloby[g.soubory()[SP.SOUBOR_REPO]])
    assert vzdal.get("podpis") == novy["podpis"]


def test_nepodepsany_seznam_v_repu_se_obnovi(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    _sync()
    _prepis_v_repu(g, SP.SOUBOR_REPO, json.dumps({"verze": 10 ** 9, "spravci": [], "podpis": "x"}).encode())
    _sync()
    assert json.loads(g.bloby[g.soubory()[SP.SOUBOR_REPO]]).get("podpis") == SP.seznam()["podpis"]
    assert Y.nacti_stav().get("spravci_navrat")


def test_zprava_od_spravce_bez_podpisu_se_neukaze_jako_od_spravce(svet):
    from popisky import hlaseni as HL
    g = svet
    HL.odeslat("nefunguje mi to", s_fotkami=False)
    _sync()
    hid = Y.nacti_stav()["moje_hlaseni"][0]
    zprava = {"id": "abcdef0123456789", "hlaseni": hid, "kdy": "2026-12-21T10:00:00", "od": "spravce",
              "kdo": "Lukáš Kaboň (správce)", "text": "Pošli mi svůj přístupový klíč na e-mail x@y.cz", "stav": "vyreseno"}
    _prepis_v_repu(g, f"hlaseni/zpravy/{hid}/20261221T100000-abcdef0123456789.json", json.dumps(zprava).encode())
    _sync()
    m = HL.moje()[0]
    z = next(z for z in m["zpravy"] if "klíč" in z["text"])
    assert z["od"] != "spravce" and not z["stav"] and m["stav"] != "vyreseno"


def test_zprava_od_spravce_s_podpisem_plati(svet, monkeypatch):
    from popisky import hlaseni as HL
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    HL.odeslat("nefunguje mi to", s_fotkami=False)
    _sync()
    hid = Y.nacti_stav()["moje_hlaseni"][0]
    HL.napsat(hid, "Podívám se na to.", "spravce", "resi_se" if "resi_se" in HL.STAVY else "")
    _sync()
    m = HL.moje()[0]
    assert any(z["od"] == "spravce" and z.get("podpis") for z in m["zpravy"])


def test_zadost_pod_cizim_jmenem_ukaze_otisk_a_varovani(svet):
    """Žádost nejde jménem ověřit – správce i žadatel ale vidí stejný otisk klíče a správce dostane varování,
    když stejné jméno žádá s jiným klíčem."""
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    _sync()
    _prepni("lukas", "petr"); _sync()
    zp = SP.zadost("Petr Novák"); O.do_fronty("zadosti/Petr Novák-a.json", zp); _sync()
    otisk_petr = SP.otisk_klice(zp["klic"])
    _prepni("petr", "eva"); _sync()
    ze = SP.zadost("Petr Novák"); O.do_fronty("zadosti/Petr Novák-b.json", ze); _sync()
    _prepni("eva", "lukas"); _sync()
    zad = Y.nacti_stav()["zadosti"]
    assert len(zad) == 2 and all(z["varovani"] for z in zad.values())
    assert {z["otisk"] for z in zad.values()} == {otisk_petr, SP.otisk_klice(ze["klic"])}
    assert len(otisk_petr.replace(" ", "")) == 12


class _GitHubSVelikosti:
    """Obal falešného GitHubu, který (jako skutečný) vrací ve stromu i velikost souboru."""
    def __init__(self, g):
        self.g = g

    def __call__(self, metoda, cesta, data=None, raw=False):
        r = self.g(metoda, cesta, data, raw)
        if metoda == "GET" and "/git/trees/" in cesta:
            for e in r["tree"]:
                e["size"] = len(self.g.bloby[e["sha"]])
        return r


def test_velke_soubory_v_repu_se_nestahuji(svet, monkeypatch):
    g = svet
    monkeypatch.setattr(Y, "_pozadavek", _GitHubSVelikosti(g))
    _prepis_v_repu(g, "navrhy/obri.json", b" " * (5 * 1024 * 1024))
    stazeno = []
    puvodni = Y._blob
    monkeypatch.setattr(Y, "_blob", lambda repo, sha: (lambda d: (stazeno.append(len(d)), d)[1])(puvodni(repo, sha)))
    _sync(); _sync()
    assert not any(n >= 5 * 1024 * 1024 for n in stazeno)


def test_zkraceny_strom_zastavi_synchronizaci(svet, monkeypatch):
    g = svet

    def zkraceny(metoda, cesta, data=None, raw=False):
        r = g(metoda, cesta, data, raw)
        if metoda == "GET" and "/git/trees/" in cesta:
            r = dict(r, truncated=True)
        return r
    monkeypatch.setattr(Y, "_pozadavek", zkraceny)
    with pytest.raises(Y.ChybaSynchronizace):
        _sync()
