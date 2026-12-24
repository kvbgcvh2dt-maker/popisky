"""Audit 4 G: obrazovka „Popsat fotky“ – lišta výsledků a průběh načítání s 1500 fotkami a 1300 osobami."""
import json
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import N, hlavicky_aplikace
from popisky import kontrola as K
from popisky import server


@pytest.fixture(scope="module")
def url():
    N.vytvor_slozky()
    srv, port = server.spust_server(0)
    yield f"http://127.0.0.1:{port}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def prazdny_prehled():
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = []
    yield
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = []


def get(url, cesta):
    try:
        with urllib.request.urlopen(urllib.request.Request(url + cesta, headers=hlavicky_aplikace(False))) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def _zaznam(zid, foto, osoba="jan novak"):
    K.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    (K.ZAZNAMY / f"{zid}.json").write_text(json.dumps({"akce": "x", "soubor": foto.name, "cesta": str(foto), "subjekty": [
        {"x": 10, "b": [0.1, 0.1, 0.1, 0.1], "osoba": osoba, "hlavni": True}]}), encoding="utf-8")


def test_prehled_se_cte_mimo_zamek_prehledu(url, monkeypatch):
    """/api/vysledky (každý návrat na Popsat fotky, konec přepočtu, hromadné akce): čtení 1500 záznamů, databáze
    a disku drželo zámek přehledu – popis na pozadí i dotaz na průběh (0,7 s) stály. Teď pod zámkem jen výměna."""
    fotky = []
    for i in range(5):
        f = N.VSTUP / f"f{i}.jpg"
        f.write_bytes(b"\xff\xd8\xff")
        fotky.append(f)
        _zaznam(f"z{i}", f, osoba=f"hrac {i}")
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = [{"id": f"z{i}", "cesta": str(f), "soubor": f.name, "jmena": []} for i, f in enumerate(fotky)]
    fotky[3].unlink()                                  # zmizela z disku -> z přehledu vypadne
    puv = K.zmeny_vysledku
    ctu = threading.Event()

    def pomale(v):
        ctu.set()
        time.sleep(0.6)                                # jako 1500 záznamů na Macu / NASu
        return puv(v)
    monkeypatch.setattr(K, "zmeny_vysledku", pomale)
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", get(url, "/api/vysledky")))
    th.start()
    assert ctu.wait(5)
    t = time.perf_counter()
    assert server.ULOHA.zamek.acquire(timeout=2)       # popis na pozadí smí zapsat další výsledek hned
    try:
        cekal = time.perf_counter() - t
        server.ULOHA.vysledky.append({"soubor": "nova.jpg", "akce": "x"})   # přibyl během čtení – nesmí se ztratit
    finally:
        server.ULOHA.zamek.release()
    t = time.perf_counter()
    k, s = get(url, "/api/prubeh?od_log=0&od_vys=0")
    assert k == 200 and time.perf_counter() - t < 0.3  # průběh nečeká na přehled
    th.join(10)
    assert cekal < 0.1, cekal
    k, r = out["r"]
    assert k == 200
    sez = r["vysledky"]
    assert [v["soubor"] for v in sez] == ["f0.jpg", "f1.jpg", "f2.jpg", "f4.jpg", "nova.jpg"]
    assert sez[0]["jmena"] == ["hrac 0"] and sez[3]["jmena"] == ["hrac 4"]
    assert [v["soubor"] for v in server.ULOHA.vysledky] == [v["soubor"] for v in sez]


def test_obnov_prehled_jedne_fotky_a_hromadne():
    f = N.VSTUP / "a.jpg"
    f.write_bytes(b"\xff\xd8\xff")
    _zaznam("za", f, osoba="petr novy")
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = [{"id": "za", "cesta": str(f), "soubor": "a.jpg", "jmena": []},
                                 {"id": "zb", "cesta": str(f), "soubor": "b.jpg", "jmena": ["puvodni"]}]
    assert server.obnov_prehled(jen_id="za") is None
    assert server.ULOHA.vysledky[0]["jmena"] == ["petr novy"]
    assert server.ULOHA.vysledky[1]["jmena"] == ["puvodni"]        # záznam zb neexistuje – položka beze změny
    v = [{"id": "za", "jmena": []}]
    assert K.obnov_vysledky(v) is v and v[0]["jmena"] == ["petr novy"]   # stará funkce dál mění na místě


def test_stav_a_popisek_bez_nacteni_cele_databaze(url, monkeypatch):
    """/api/stav a /api/akce (každý výběr popisku) četly celou databázi (1300 osob) kvůli názvům klubů."""
    (N.SOUPISKY / "HC Domácí.csv").write_text("1;Jan Novák\n", encoding="utf-8")
    (N.SOUPISKY / "FC Hosté.csv").write_text("2;Petr Starý\n", encoding="utf-8")
    (N.TVARE / "Fotbal").mkdir(parents=True, exist_ok=True)
    (N.TVARE / "Hokej").mkdir(parents=True, exist_ok=True)
    from popisky.databaze import Databaze
    db = Databaze()
    ocekavane = {"kluby": list(db.soupisky), "skupiny": db.skupiny()}
    a = N.Akce(nazev="Zapas", popisek="x", tymy=[("hc domaci", ""), ("FC Hosté", "")])
    N.uloz_akci(a, N.AKCE / "Zapas.txt")
    nacteno = [0]
    puv = server.Databaze.nacti

    def pocitej(self):
        nacteno[0] += 1
        return puv(self)
    monkeypatch.setattr(server.Databaze, "nacti", pocitej)
    k, s = get(url, "/api/stav")
    assert k == 200 and s["kluby"] == ocekavane["kluby"] and s["skupiny"] == ocekavane["skupiny"]
    k, r = get(url, "/api/akce?nazev=Zapas")
    assert k == 200 and [t["klub"] for t in r["tymy"]] == ["HC Domácí", "FC Hosté"]   # starší zápis názvu = klub z databáze
    assert nacteno[0] == 0, nacteno[0]


def test_odznak_kontroly_bez_seznamu_fotek(url):
    f = N.VSTUP / "k.jpg"
    f.write_bytes(b"\xff\xd8\xff")
    K.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    (K.ZAZNAMY / "zk.json").write_text(json.dumps({"akce": "x", "soubor": "k.jpg", "cesta": str(f), "subjekty": [
        {"x": 1, "hlavni": True, "problem": "neznámá tvář"}]}), encoding="utf-8")
    k, plny = get(url, "/api/kontrola/seznam?jen=1")
    k2, pocty = get(url, "/api/kontrola/seznam?jen=1&pocty=1")
    assert k == k2 == 200 and len(plny["fotky"]) == 1 and pocty["fotky"] == []
    assert pocty["akce"] == plny["akce"] and pocty["akce"][0]["ke_kontrole"] == 1


def test_okno_bere_jen_pocty_a_stav():
    ui = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'api("/api/kontrola/seznam?jen=1")' not in ui
    assert 'await api("/api/prubeh");' not in ui        # start okna: jen stav úlohy, ne všech 1500 výsledků


def test_nahledy_listy_vydrzi_1500_fotek_a_kontrolu():
    """Mezipaměť náhledů: 1500 náhledů lišty (~31 kB) se vejde a otevírání fotek v Kontrole (1600 px, ~330 kB)
    je nevytlačí (dřív 24 MB pro všechno: po 70 otevřených fotkách zbylo v mezipaměti 47 z 1500)."""
    male, velke = server._mezipamet_nahledu(360), server._mezipamet_nahledu(1600)
    assert male is not velke and server._mezipamet_nahledu(220) is male
    m, v = server._LRU(male.max), server._LRU(velke.max)
    for i in range(1500):
        m.put((f"/f/{i}.jpg", 1, 1, 360), b"x" * 31 * 1024)
    for i in range(70):
        v.put((f"/f/{i}.jpg", 1, 1, 1600), b"y" * 330 * 1024)
    assert all(m.get((f"/f/{i}.jpg", 1, 1, 360)) for i in range(1500))


def test_nahled_po_zapisu_nahradi_stary():
    """Po zápisu do fotky (jiný čas změny) starý náhled téže fotky z mezipaměti zmizí – nezabírá místo platným."""
    m = server._LRU(max_bajtu=1000)
    m.put(("/f/a.jpg", 10, 1, 360), b"a" * 100)
    m.put(("/f/a.jpg", 10, 1, 1600), b"A" * 100)       # jiná velikost náhledu téže fotky zůstává
    m.put(("/f/a.jpg", 12, 2, 360), b"b" * 100)
    assert m.get(("/f/a.jpg", 10, 1, 360)) is None and m.get(("/f/a.jpg", 12, 2, 360)) == b"b" * 100
    assert m.get(("/f/a.jpg", 10, 1, 1600)) == b"A" * 100 and m.bajtu == 200
    for i in range(20):                                # vytlačení: pomocný index se čistí taky
        m.put((f"/f/{i}.jpg", 1, 1, 360), b"z" * 100)
    assert m.bajtu <= 1000 and len(m.posledni) == len(m.d)
    k = server._LRU(max_bajtu=100)                     # jiné klíče (řetězce) fungují jako dřív
    k.put("a", b"x" * 60); k.put("b", b"y" * 60)
    assert k.get("a") is None and k.get("b") == b"y" * 60
