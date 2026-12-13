"""API aplikace: běh úloh, hlídání složky (FTP), zastavení, chybové stavy a bezpečnost."""
import base64, json, shutil, threading, time, urllib.request, urllib.error
import pytest
from conftest import hlavicky_aplikace, N, DATA, osoba, akce
from popisky import server


@pytest.fixture(scope="module")
def url():
    server.N.vytvor_slozky()
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def bez_finderu(monkeypatch):
    otevreno = []
    monkeypatch.setattr(server, "_otevri", otevreno.append)
    monkeypatch.setattr(server, "_ukaz_soubor", otevreno.append)
    return otevreno


def get(url, cesta, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url + cesta, headers=hlavicky_aplikace(False))) as r:
            return (r.status, r.read()) if raw else (r.status, json.load(r))
    except urllib.error.HTTPError as e:
        return e.code, (e.read() if raw else json.load(e))


def post(url, cesta, data):
    req = urllib.request.Request(url + cesta, json.dumps(data).encode(), hlavicky_aplikace())
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def dokonci(url, limit=60):
    t = time.time()
    while time.time() - t < limit:
        k, s = get(url, "/api/prubeh")
        if not s["bezi"]:
            return s
        time.sleep(0.3)
    raise AssertionError("úloha nedoběhla")


def test_stranka_a_stav(url):
    k, b = get(url, "/", raw=True)
    assert k == 200 and b"<title>Popisky</title>" in b
    k, s = get(url, "/api/stav")
    assert k == 200 and s["jazyk"] == "cs" and "akce" in s


def test_akce_pres_api(url):
    k, r = post(url, "/api/akce", {"nazev": 'Zápas: "A/B"?', "popisek": "X %JMENA%", "tymy": [{"klub": "", "barva": "bílá"}]})
    assert k == 200 and r["nazev"] == "Zápas AB"
    k, a = get(url, "/api/akce?nazev=" + urllib.request.quote(r["nazev"]))
    assert a["popisek"] == "X %JMENA%" and a["tymy"] == []
    assert post(url, "/api/akce", {"nazev": "  "})[0] == 400


def test_popsani_celé_slozky(url):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    akce("api", popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    for f in ("obama2.jpg", "obama_small.jpg", "two_people.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    assert post(url, "/api/spustit", {"akce": "api", "vstup": str(N.VSTUP), "na_miste": False})[0] == 200
    assert post(url, "/api/spustit", {"akce": "api", "vstup": str(N.VSTUP)})[0] == 409   # dvakrát nejde
    s = dokonci(url)
    assert s["hotovo"] == 3 and len(s["vysledky"]) == 3
    jm = {v["soubor"]: v["jmena"] for v in s["vysledky"]}
    assert jm["obama2.jpg"] == ["Barack Obama"] and "Barack Obama" in jm["two_people.jpg"]
    assert (N.HOTOVO / "api" / "_prehled.csv").read_text(encoding="utf-8-sig").count("\n") == 4
    k, img = get(url, "/api/nahled?akce=api&soubor=obama2.jpg", raw=True)
    assert k == 200 and img[:2] == b"\xff\xd8"


def test_hlidani_slozky_ftp_a_zastaveni(url):
    akce("ftp", popisek="%JMENA%", prepsat_popisek=True)
    vstup = N.VSTUP / "ftp"; vstup.mkdir()
    assert post(url, "/api/spustit", {"akce": "ftp", "vstup": str(vstup), "hlidat": True})[0] == 200
    time.sleep(1)
    # simulace FTP: soubor se zapisuje postupně
    data = (DATA / "obama2.jpg").read_bytes()
    with open(vstup / "z_ftp.jpg", "wb") as f:
        f.write(data[:5000]); f.flush(); time.sleep(0.8)
        f.write(data[5000:])
    t = time.time()
    while time.time() - t < 20:
        s = get(url, "/api/prubeh")[1]
        if s["hotovo"] >= 1:
            break
        time.sleep(0.3)
    assert s["hotovo"] == 1 and s["bezi"], "hlídání má fotku popsat a běžet dál"
    assert "chyba" not in s["vysledky"][0], s["vysledky"][0]       # nesmí číst nedopsaný soubor
    post(url, "/api/zastavit", {})
    s = dokonci(url, 15)
    assert s["hotovo"] == 1


def test_spatne_vstupy(url):
    assert post(url, "/api/spustit", {"akce": "x", "vstup": "/neexistuje"})[0] == 400
    k, s = post(url, "/api/spustit", {"akce": "neexistujici-akce", "vstup": str(N.VSTUP)})
    assert k == 404 and not get(url, "/api/prubeh")[1]["bezi"]        # odmítne hned, nic nezůstane „běžet“
    assert post(url, "/api/spustit", {"vstup": str(N.VSTUP)})[0] in (400, 404)
    assert post(url, "/api/nastaveni", {"klic": "JISTA_SHODA", "hodnota": "0"})[0] == 400
    assert post(url, "/api/nastaveni", {"klic": "ZNAK_KODU", "hodnota": ""})[0] == 400
    assert post(url, "/api/sprava", {"op": "rm -rf"})[0] == 400
    assert post(url, "/api/import_popisek", {"nazev_souboru": "a.exe", "data": ""})[0] == 400
    assert post(url, "/api/import_kody", {"nazev_souboru": "a.txt", "text": "nesmysl"})[0] == 400
    assert get(url, "/api/neexistuje")[0] == 404


def test_path_traversal(url):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    for cesta in ("/api/nahled?akce=..&soubor=nastaveni.txt", "/api/nahled?akce=../../..&soubor=etc/passwd",
                  "/api/foto?jmeno=Barack%20Obama&soubor=../../../nastaveni.txt"):
        k, b = get(url, cesta, raw=True)
        assert k == 404, cesta
    assert get(url, "/api/foto?jmeno=Barack%20Obama&soubor=0.jpg", raw=True)[0] == 200


def test_import_export_pres_api(url, bez_finderu):
    k, r = post(url, "/api/import_kody", {"nazev_souboru": "k.txt", "text": "v17\tJan Novák\tHC V\n"})
    assert k == 200 and r["vytvoreno"][0]["klub"] == "HC V"
    k, r = post(url, "/api/export_kody", {"kluby": [{"klub": "HC V", "zkratka": "v"}]})
    assert k == 200 and bez_finderu                               # soubor se ukázal ve Finderu
    akce("xmp", popisek="Ahoj %JMENA%", klicova_slova=["a"])
    k, r = post(url, "/api/export_popisek", {"akce": "xmp"})
    b64 = base64.b64encode((N.KOREN / "export" / "xmp.XMP").read_bytes()).decode()
    k, r = post(url, "/api/import_popisek", {"nazev_souboru": "xmp.XMP", "data": b64})
    assert r["popisek"] == "Ahoj %JMENA%" and r["klicova_slova"] == ["a"]
    b64 = base64.b64encode((DATA / "obama2.jpg").read_bytes()).decode()     # import z fotky
    k, r = post(url, "/api/import_popisek", {"nazev_souboru": "f.jpg", "data": b64})
    assert k == 200 and "Obama" in r["popisek"]


def test_jazyk_hlaseni(url):
    post(url, "/api/nastaveni", {"klic": "JAZYK", "hodnota": "hu"})
    k, r = post(url, "/api/sprava", {"op": "vytvor_klub", "nazev": ""})
    assert r["chyba"] == "Add meg a klub nevét."
    post(url, "/api/nastaveni", {"klic": "JAZYK", "hodnota": "xx"})          # neplatný jazyk se ignoruje
    assert get(url, "/api/stav")[1]["jazyk"] == "hu"
    post(url, "/api/nastaveni", {"klic": "JAZYK", "hodnota": "cs"})


def test_uceni_pres_api(url):
    k, _ = post(url, "/api/naucit", {})
    s = dokonci(url)
    assert k == 200 and any("Prošel jsem" in l["text"] for l in s["log"])
