"""2.6.0 – útoky na místní server a UI (audit B1): klíč relace, cesty mimo databázi, obrázkové bomby,
slowloris, požadavky z jiného webu na localhostu."""
import http.client, json, socket, time
import pytest
from conftest import N, hlavicky_aplikace
from popisky import server


@pytest.fixture
def srv():
    s, port = server.spust_server(0)
    yield port
    s.shutdown()


def poz(port, metoda, cesta, telo=None, hlavicky=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{port}"}
    h.update(hlavicky or {})
    c.request(metoda, cesta, body=telo, headers=h)
    r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def sprava(port, **d):
    return poz(port, "POST", "/api/sprava", json.dumps(d), hlavicky_aplikace())


# ---------------------------------------------------------------- 1) klíč relace dostane kdokoli z počítače
def test_klic_relace_jen_pro_okno_aplikace(srv, monkeypatch):
    """Jiný místní uživatel / proces bez cookie a bez spouštěcího klíče stránku (a s ní TOKEN) nedostane."""
    monkeypatch.setattr(server, "VYZADOVAT_SPUSTECI_KLIC", True)
    k, b, h = poz(srv, "GET", "/")
    assert k == 403 and server.TOKEN.encode() not in b
    k, b, h = poz(srv, "GET", "/?k=spatny")
    assert k == 403 and server.TOKEN.encode() not in b
    k, b, h = poz(srv, "GET", f"/?k={server.SPUSTECI_KLIC}")          # okno, které otevřela aplikace
    assert k == 200 and server.TOKEN.encode() in b
    k, b, h = poz(srv, "GET", "/", hlavicky={"Cookie": f"popisky={server.TOKEN}"})   # obnovení okna
    assert k == 200


# ---------------------------------------------------------------- 2) path traversal ve skupinách / klubech
def test_prejmenuj_skupinu_presune_cizi_slozku(srv, tmp_path):
    venku = tmp_path / "Soukrome dokumenty"
    venku.mkdir()
    (venku / "smlouva.pdf").write_text("tajne")
    k, b, _h = sprava(srv, op="prejmenuj_skupinu", stary=str(venku), novy="Ukradeno")
    presunuto = (N.TVARE / "Ukradeno" / "smlouva.pdf").exists()
    assert venku.exists() and not presunuto, f"složka mimo databázi byla přesunuta do Tváří ({k} {b[:80]!r})"


def test_smaz_skupinu_tecky_smaze_soupisky(srv):
    N.SOUPISKY.mkdir(parents=True, exist_ok=True)
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n17;Jan Novák;\n", encoding="utf-8")
    k, b, _h = sprava(srv, op="smaz_skupinu", nazev="../soupisky")
    assert (N.SOUPISKY / "HC Test.csv").exists(), f"„skupina“ ../soupisky smazala soupisky ({k} {b[:80]!r})"


def test_sluc_skupinu_zdroj_neni_overen(srv):
    (N.TVARE / "Politici").mkdir(parents=True, exist_ok=True)
    venku = N.KOREN / "venku_skupina"
    (venku / "Cizi Osoba").mkdir(parents=True, exist_ok=True)
    try:
        k, b, _h = sprava(srv, op="sluc", typ="skupina", zdroj="../../venku_skupina", cil="Politici")
        assert not (N.TVARE / "Politici" / "Cizi Osoba").exists(), f"zdroj mimo Tváře se sloučil ({k})"
    finally:
        import shutil
        shutil.rmtree(venku, ignore_errors=True)


def test_prejmenuj_klub_mimo_soupisky(srv):
    venku = N.KOREN / "cizi_tabulka.csv"
    venku.write_text("cislo;jmeno;post\n1;X Y;\n", encoding="utf-8")
    try:
        k, b, _h = sprava(srv, op="prejmenuj_klub", stary="../../cizi_tabulka", novy="Klub Z")
        assert venku.exists(), f"soubor mimo soupisky byl přesunut ({k} {b[:80]!r})"
    finally:
        venku.unlink(missing_ok=True)
        (N.SOUPISKY / "Klub Z.csv").unlink(missing_ok=True)


# ---------------------------------------------------------------- 3) dekompresní bomba v náhledech
def test_nahled_velke_male_fotky_dekoduje_v_plne_velikosti(srv, tmp_path, monkeypatch):
    """Jednobarevný JPEG 5000×5000 má jen ~400 kB → _obrazek ho čte IMREAD_COLOR (75 MB RAM na jeden náhled;
    6200×6200 pod 600 kB = 115 MB, mřížka 50 náhledů = GB). Rozhodovat se má podle rozměrů, ne podle velikosti souboru."""
    import cv2, numpy as np
    f = tmp_path / "bomba.jpg"
    f.write_bytes(cv2.imencode(".jpg", np.full((5000, 5000, 3), 128, np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 50])[1].tobytes())
    assert f.stat().st_size < 600_000
    priznaky = []
    puvodni = server.cv2.imread

    def zaznam(p, flag=cv2.IMREAD_COLOR):
        priznaky.append(flag)
        return puvodni(p, flag)
    monkeypatch.setattr(server.cv2, "imread", zaznam)
    server.POVOLENE_NAHLEDY.add(str(f.resolve()))
    k, _b, _h = poz(srv, "GET", f"/api/nahled?cesta={f}", hlavicky=hlavicky_aplikace(False))
    assert k == 200
    assert priznaky and priznaky[0] != cv2.IMREAD_COLOR, "25 Mpx fotka pro náhled 360 px dekódována v plné velikosti"


# ---------------------------------------------------------------- 4) spojení bez časového limitu (slowloris)
def test_neuplny_pozadavek_drzi_vlakno_navzdy(srv):
    assert server.Handler.timeout is not None, "Handler.timeout=None – neúplná hlavička / krátké tělo drží vlákno navždy"


# ---------------------------------------------------------------- 5) GET z jiného portu na localhostu (same-site)
def test_get_ze_sesterskeho_webu_projde(srv):
    """Stránka z http://127.0.0.1:JINY_PORT je pro prohlížeč same-site → SameSite=Strict cookie se pošle,
    <img>/GET nemá Origin. Server Sec-Fetch-Site nekontroluje (GET má vedlejší účinky: přehodnocení záznamu,
    stahování z GitHubu u /api/statistiky?obnovit=1)."""
    h = dict(hlavicky_aplikace(False), **{"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "no-cors",
                                          "Sec-Fetch-Dest": "image"})
    k, _b, _h = poz(srv, "GET", "/api/stav", hlavicky=h)
    assert k == 403, "GET s cookie z jiného původu (same-site) projde"


# ---------------------------------------------------------------- ověřeně v pořádku
def test_OK_csrf_dns_rebinding_cors(srv):
    assert poz(srv, "GET", "/", host=f"zly.example:{srv}")[0] == 403
    assert poz(srv, "GET", "/", hlavicky={"Origin": "null"})[0] == 403
    assert poz(srv, "POST", "/api/pruvodce", "{}", dict(hlavicky_aplikace(), Origin="null"))[0] == 403
    # formulář z cizí stránky: bez X-Popisky-Token, text/plain
    assert poz(srv, "POST", "/api/vychozi", "{}", {"Cookie": f"popisky={server.TOKEN}", "Content-Type": "text/plain"})[0] == 403
    k, _b, h = poz(srv, "GET", "/api/stav", hlavicky=hlavicky_aplikace(False))
    assert k == 200 and "Access-Control-Allow-Origin" not in h
    # nahrání zálohy / databáze bez klíče
    assert poz(srv, "POST", "/api/zaloha/nahrat", b"PK", {"Cookie": f"popisky={server.TOKEN}"})[0] == 403


def test_OK_cesty_v_get(srv):
    h = hlavicky_aplikace(False)
    for c in ("/api/vyrez?jmeno=x&typ=plus&id=../../../nastaveni", "/api/uceni/tvar?z=../../nastaveni&i=0",
              "/api/zapis/historie/nahled?id=../../x", "/api/kontrola/obrazek?id=../../nastaveni",
              "/api/sablona?nazev=../../nastaveni", "/api/akce?nazev=..", "/api/nahled?akce=../..&soubor=nastaveni.txt"):
        k, b, _h = poz(srv, "GET", c, hlavicky=h)
        assert k in (200, 404, 400) and b"AKTUALIZACE_URL" not in b, c


def test_OK_spatna_content_length(srv):
    c = http.client.HTTPConnection("127.0.0.1", srv, timeout=10)
    c.putrequest("POST", "/api/pruvodce"); c.putheader("Host", f"127.0.0.1:{srv}")
    for k, v in hlavicky_aplikace().items():
        c.putheader(k, v)
    c.putheader("Content-Length", "abc"); c.endheaders()
    assert c.getresponse().status == 400
