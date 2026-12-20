"""Zabezpečení: místní server (CSRF, DNS rebinding, klíč relace), cesty, exiftool, pickle, síť, novinky."""
import http.client, io, json, pickle, shutil, socket, urllib.request
import numpy as np, pytest
from conftest import N, DATA, osoba, hlavicky_aplikace
import sys
from popisky import server
sys.path.insert(0, str(N.PROGRAM))


@pytest.fixture
def srv():
    s, port = server.spust_server(0)
    yield port
    s.shutdown()


def pozadavek(port, metoda, cesta, telo=None, hlavicky=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{port}"}
    h.update(hlavicky or {})
    c.request(metoda, cesta, body=telo, headers=h)
    r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def test_stranka_dostane_klic_a_bezpecnostni_hlavicky(srv):
    k, b, h = pozadavek(srv, "GET", "/")
    assert k == 200 and server.TOKEN.encode() in b and b"__POPISKY_TOKEN__" not in b
    assert "SameSite=Strict" in h["Set-Cookie"] and "HttpOnly" in h["Set-Cookie"]
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"] and h["X-Frame-Options"] == "DENY"
    assert h["X-Content-Type-Options"] == "nosniff"


def test_api_bez_klice_je_zakazane(srv):
    assert pozadavek(srv, "GET", "/api/stav")[0] == 403
    assert pozadavek(srv, "GET", "/api/stav", hlavicky=hlavicky_aplikace(False))[0] == 200
    # cizí stránka (CSRF): cookie se cross-site neposílá a klíč nezná
    telo = json.dumps({"op": "smaz_osoby", "jmena": ["x"]})
    assert pozadavek(srv, "POST", "/api/sprava", telo, {"Content-Type": "text/plain"})[0] == 403
    # ani se správnou cookie (např. stejný web na jiném portu) bez hlavičky s klíčem
    assert pozadavek(srv, "POST", "/api/sprava", telo, {"Cookie": f"popisky={server.TOKEN}",
                                                       "Content-Type": "application/json"})[0] == 403
    assert pozadavek(srv, "POST", "/api/sprava", telo, {"Cookie": "popisky=spatny", "X-Popisky-Token": "spatny",
                                                       "Content-Type": "application/json"})[0] == 403


def test_dns_rebinding_a_cizi_origin(srv):
    # útočníkova doména přesměrovaná na 127.0.0.1 → jiný Host
    assert pozadavek(srv, "GET", "/", host=f"zly-web.cz:{srv}")[0] == 403
    assert pozadavek(srv, "GET", "/api/stav", hlavicky=hlavicky_aplikace(False), host="zly-web.cz")[0] == 403
    h = dict(hlavicky_aplikace(), Origin="https://zly-web.cz")
    assert pozadavek(srv, "POST", "/api/pruvodce", "{}", h)[0] == 403
    h = dict(hlavicky_aplikace(), Origin=f"http://127.0.0.1:{srv}")
    assert pozadavek(srv, "POST", "/api/pruvodce", "{}", h)[0] == 200
    assert pozadavek(srv, "OPTIONS", "/api/pruvodce")[0] == 403      # žádný CORS
    assert pozadavek(srv, "PUT", "/api/pruvodce", "{}")[0] == 403


def test_post_vyzaduje_json_a_limit_velikosti(srv):
    h = dict(hlavicky_aplikace(), **{"Content-Type": "text/plain"})
    assert pozadavek(srv, "POST", "/api/pruvodce", "{}", h)[0] == 400
    h = hlavicky_aplikace()
    assert pozadavek(srv, "POST", "/api/pruvodce", "[1,2]", h)[0] == 400
    c = http.client.HTTPConnection("127.0.0.1", srv, timeout=10)
    c.putrequest("POST", "/api/akce"); c.putheader("Host", f"127.0.0.1:{srv}")
    for k, v in h.items():
        c.putheader(k, v)
    c.putheader("Content-Length", str(server.MAX_TELO + 1)); c.endheaders()
    assert c.getresponse().status == 400


def test_akce_nelze_cist_ani_psat_mimo_slozku(srv):
    tajne = N.KOREN / "tajne.txt"
    tajne.write_text("POPISEK:\nheslo123\n", encoding="utf-8")
    h = hlavicky_aplikace(False)
    for jm in ("../tajne", "..%2Ftajne", "/etc/passwd", ".skryta", "a\\b"):
        k, b, _h = pozadavek(srv, "GET", "/api/akce?nazev=" + jm, hlavicky=h)
        assert k in (400, 404) and b"heslo123" not in b
    k, b, _h = pozadavek(srv, "POST", "/api/akce", json.dumps({"nazev": "../../venku", "popisek": "x"}), hlavicky_aplikace())
    assert not (N.KOREN.parent / "venku.txt").exists() and not (N.KOREN / "venku.txt").exists()
    assert k == 400 or (N.AKCE / f"{json.loads(b)['nazev']}.txt").exists()
    tajne.unlink()


def test_nahled_a_fotky_jen_z_povolenych_mist(srv):
    h = hlavicky_aplikace(False)
    assert pozadavek(srv, "GET", "/api/nahled?cesta=/etc/passwd", hlavicky=h)[0] == 404
    assert pozadavek(srv, "GET", "/api/nahled?akce=..&soubor=../nastaveni.txt", hlavicky=h)[0] == 404
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert pozadavek(srv, "GET", "/api/foto?jmeno=Joe%20Biden&soubor=../../../nastaveni.txt", hlavicky=h)[0] == 404


def test_otevrit_neotevre_program(srv, monkeypatch):
    otevreno = []
    monkeypatch.setattr(server, "_otevri", otevreno.append)
    app = N.KOREN / "Zly.app"; app.mkdir(exist_ok=True)
    skript = N.KOREN / "zly.command"; skript.write_text("echo hack")
    for c in (str(app), str(skript), "relativni", "/neexistuje"):
        pozadavek(srv, "POST", "/api/otevrit", json.dumps({"cesta": c}), hlavicky_aplikace())
    pozadavek(srv, "POST", "/api/otevrit", json.dumps({"co": "hotovo", "akce": "../../.."}), hlavicky_aplikace())
    assert otevreno == []
    pozadavek(srv, "POST", "/api/otevrit", json.dumps({"cesta": str(N.VSTUP)}), hlavicky_aplikace())
    assert otevreno == [N.VSTUP]
    shutil.rmtree(app); skript.unlink()


def test_exiftool_nepustí_vlozene_prikazy(tmp_path):
    from popisky.metadata import ExifTool
    f = tmp_path / "-o.jpg"
    shutil.copy(DATA / "obama.jpg", f)
    et = ExifTool()
    try:
        zly = "Ahoj\n-execute\n-o\n/tmp/hack.jpg\r\n-delete_original!\x00\x1b"
        et.zapis(f, popisek=zly, osoby=["A\n-o\n/tmp/x"], pridat_slova=["k\r-execute"], pole={"mesto": "X\n-o\n/tmp/hack2"})
        m = et.precti(f)
    finally:
        et.zavri()
    assert "-execute" in m["popisek"]               # zůstal jen jako text uvnitř popisku
    assert not __import__("os").path.exists("/tmp/hack.jpg") and not __import__("os").path.exists("/tmp/x")
    assert "\x00" not in m["popisek"] and "\x1b" not in m["popisek"]


def test_skodlivy_pickle_se_nespusti(tmp_path, monkeypatch):
    from popisky import databaze as D
    stopa = tmp_path / "spusteno"

    class Zly:
        def __reduce__(self):
            return (open, (str(stopa), "w"))
    monkeypatch.setattr(D, "NAUCENE", tmp_path)
    (tmp_path / "galerie-sface-2021dec.pkl").write_bytes(pickle.dumps({"x": {"plus": [Zly()]}}))
    assert D.nacti_naucene("sface-2021dec") == {} and not stopa.exists()
    D.uloz_naucene({"jan novak": {"jmeno": "Jan Novák", "plus": [np.ones(128)], "minus": []}}, "sface-2021dec")
    assert (tmp_path / "galerie-sface-2021dec.npz").exists()
    with np.load(tmp_path / "galerie-sface-2021dec.npz", allow_pickle=False) as z:
        assert "__meta__" in z.files
    assert D.nacti_naucene("sface-2021dec")["jan novak"]["jmeno"] == "Jan Novák"


def test_sit_jen_https_a_bezpecne_presmerovani():
    from popisky import sit
    import urllib.error
    with pytest.raises(ValueError):
        sit.otevri("http://example.com")
    h = sit._Presmerovani({"api.github.com"})
    req = urllib.request.Request("https://api.github.com/x", headers={"Authorization": "Bearer tajne"})
    with pytest.raises(urllib.error.HTTPError):
        h.redirect_request(req, io.BytesIO(), 302, "", {}, "https://zly-web.cz/ukradni")
    with pytest.raises(urllib.error.HTTPError):
        h.redirect_request(req, io.BytesIO(), 302, "", {}, "http://api.github.com/x")
    novy = h.redirect_request(req, io.BytesIO(), 301, "", {}, "https://api.github.com/repositories/1")
    assert novy.get_header("Authorization") == "Bearer tajne"
    h2 = sit._Presmerovani(None)
    novy = h2.redirect_request(req, io.BytesIO(), 302, "", {}, "https://objects.githubusercontent.com/f")
    assert not novy.has_header("Authorization")
    assert sit.ssl_kontext().verify_mode.name == "CERT_REQUIRED"


def test_nazvy_bez_ridicich_znaku():
    from popisky.sprava import _cisty
    assert _cisty("../../x\x00y\x1b") == "xy" or "/" not in _cisty("../../x\x00y\x1b")
    assert "\x00" not in _cisty("a\x00b") and len(_cisty("a" * 500)) == 120


# ------------------------------------------------------------------ novinky po aktualizaci
def test_novinky_po_preskoceni_verzi(monkeypatch):
    from popisky import aktualizace as A
    monkeypatch.setattr(A, "verze_programu", lambda: "1.3.0")
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    N.nastav_hodnotu("NOVINKY_VIDENE", "1.1.0")
    r = server._novinky()
    assert [h["verze"] for h in r["novinky"]] == ["1.3.0", "1.2.0", "1.1.1"]
    assert all(h["poznamky"]["cs"] and h["poznamky"]["hu"] for h in r["novinky"])
    N.nastav_hodnotu("NOVINKY_VIDENE", "1.3.0")
    assert server._novinky()["novinky"] == []


def test_novinky_nova_instalace_a_stara_verze(monkeypatch):
    from popisky import aktualizace as A
    monkeypatch.setattr(A, "verze_programu", lambda: "1.3.0")
    N.nastav_hodnotu("NOVINKY_VIDENE", "")
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ne")
    assert server._novinky()["novinky"] == []                    # nová instalace: jen průvodce
    assert N.nacti_nastaveni()["NOVINKY_VIDENE"] == "1.3.0"
    # aktualizace z 1.1.0, která o novinkách ještě nic nevěděla
    N.nastav_hodnotu("NOVINKY_VIDENE", ""); N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    stara = N.KOREN / "program_stara"; stara.mkdir(exist_ok=True); (stara / "verze.txt").write_text("1.1.0")
    try:
        assert [h["verze"] for h in server._novinky()["novinky"]] == ["1.3.0", "1.2.0", "1.1.1"]
    finally:
        shutil.rmtree(stara)


def test_novinky_z_manifestu_pro_nastaveni():
    from popisky import aktualizace as A
    m = {"aplikace": {"verze": "9.0.0", "poznamky": {"cs": "nejnovější"}},
         "historie": [{"verze": "8.0.0", "poznamky": {"cs": "osmička"}}, {"verze": "1.0.0", "poznamky": {"cs": "stará"}},
                      {"verze": "8.5.0", "poznamky": "špatně"}]}
    n = A.novinky_od(m, "1.3.0")
    assert [h["verze"] for h in n] == ["9.0.0", "8.0.0"]


def test_znamka_zivota_pro_rezim_prohlizece(srv):
    server.POSLEDNI_ZNAMKA = 0
    assert pozadavek(srv, "GET", "/api/zije")[0] == 403                     # i tohle jen pro okno aplikace
    assert pozadavek(srv, "GET", "/api/zije", hlavicky=hlavicky_aplikace(False))[0] == 200
    assert server.POSLEDNI_ZNAMKA > 0


def test_app_spoustec_bez_terminalu(tmp_path, monkeypatch):
    import app
    monkeypatch.setattr(app, "PROGRAM", tmp_path / "program")
    p = tmp_path / "Popisky.app" / "Contents" / "MacOS" / "Popisky"
    p.parent.mkdir(parents=True); p.write_text("#!/bin/bash\nexec stary\n")
    app.obnov_app_spoustec()
    t = p.read_text()
    assert '"$@"' in t and "</dev/null" in t and "Terminal" not in t


# ------------------------------------------------------------------ druhé kolo zpevnění
class _Klicenka:
    def __init__(self):
        self.d = {}

    def set_password(self, s, u, v):
        self.d[(s, u)] = v

    def get_password(self, s, u):
        return self.d.get((s, u))

    def delete_password(self, s, u):
        self.d.pop((s, u), None)


def test_klic_v_klicence_a_prevod_ze_souboru(monkeypatch):
    from popisky import synchronizace as Y
    Y.uloz_klic("github_pat_STARY_SOUBOR_1234567890")          # bez Klíčenky → soubor 600
    assert Y.KLIC.exists()
    kr = _Klicenka()
    monkeypatch.setattr(Y, "_klicenka", lambda: kr)
    Y._klic_cache["v"] = None
    assert Y._klic() == "github_pat_STARY_SOUBOR_1234567890"     # převede se do Klíčenky…
    assert not Y.KLIC.exists() and Y.kde_je_klic() == "klicenka"  # …a soubor zmizí
    Y.uloz_klic("github_pat_NOVY_KLIC_0987654321")
    assert kr.get_password(Y.SLUZBA_KLICENKA, Y.UCET_KLICENKA) == "github_pat_NOVY_KLIC_0987654321" and not Y.KLIC.exists()
    Y.uloz_klic("")
    assert not kr.d and not Y.ma_klic()


def test_vstupni_slozka_jen_skutecne_jpegy_bez_odkazu(tmp_path):
    from popisky.zpracovani import soubory_ve_slozce
    shutil.copy(DATA / "obama.jpg", tmp_path / "ok.jpg")
    (tmp_path / "falesny.jpg").write_bytes(b"#!/bin/sh\necho hack\n")
    (tmp_path / "prazdny.jpg").write_bytes(b"")
    tajne = tmp_path.parent / "tajne.jpg"; shutil.copy(DATA / "obama.jpg", tajne)
    (tmp_path / "odkaz.jpg").symlink_to(tajne)
    assert [p.name for p in soubory_ve_slozce(tmp_path)] == ["ok.jpg"]


def test_limit_pixelu_proti_dekompresni_bombe():
    import os
    assert int(os.environ["OPENCV_IO_MAX_IMAGE_PIXELS"]) <= 2 ** 28


def test_zip_bomba_v_balicku_od_kolegy(tmp_path):
    import zipfile
    from popisky.sdileni import sloucit, ChybaSdileni, FORMAT, VERZE
    b = tmp_path / "bomba.zip"
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "verze": VERZE}))
        z.writestr("tvare/Politici/X/0.jpg", b"\0" * (80 * 1024 * 1024))
    with pytest.raises(ChybaSdileni):
        sloucit(b)


def test_nesmyslne_otisky_od_kolegy_se_zahodi():
    import base64
    from popisky.sdileni import _text_na_emb
    for spatny in (np.zeros(10, np.float32), np.full(128, np.nan, np.float32), np.ones(100_000, np.float32)):
        with pytest.raises(ValueError):
            _text_na_emb(base64.b64encode(spatny.tobytes()).decode())
    assert _text_na_emb(base64.b64encode(np.ones(128, np.float32).tobytes()).decode()).shape == (128,)


def test_adresa_aktualizaci_jen_https(srv):
    for spatna in ("http://zly.cz/m.json", "file:///etc/passwd", "/etc/passwd", "ftp://x"):
        k, _b, _h = pozadavek(srv, "POST", "/api/aktualizace/nastaveni", json.dumps({"url": spatna}), hlavicky_aplikace())
        assert k == 400


def test_soukrome_slozky_jen_pro_vlastnika():
    import stat
    N.vytvor_slozky()
    assert stat.S_IMODE(N.DATABAZE.stat().st_mode) == 0o700


def test_spoustene_programy_s_plnou_cestou():
    src = (N.PROGRAM / "popisky" / "server.py").read_text()
    assert 'Popen(["open"' not in src and 'Popen(["xdg-open"' not in src


def test_vsechna_rozhrani_snesou_nesmysly(srv, monkeypatch):
    """Fuzzing: každé POST/GET rozhraní dostane prázdná, špatně typovaná a zlomyslná data – nikdy 500, server žije dál."""
    import re as _re
    monkeypatch.setattr(server, "_otevri", lambda *a: None)
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a: None)
    monkeypatch.setattr(server, "_vyber_slozku", lambda *a, **k: None)
    src = (N.PROGRAM / "popisky" / "server.py").read_text()
    cesty = sorted(set(_re.findall(r'u\.path == "(/api/[a-z_/]+)"', src)) - {"/api/restart", "/api/kontakt"})
    assert len(cesty) > 40
    zle = [{}, {"x": 1}, {"akce": "../../etc/passwd", "nazev": "../x", "id": "../../nastaveni", "jmeno": "\x00\n-o",
                       "cesta": "/etc", "ids": ["../a", 5, None], "op": "neexistuje", "klic": "JAZYK", "hodnota": ["x"],
                       "prirazeni": [{"i": 999, "co": "osoba"}], "repo": "a/b/c", "data": "%%%", "url": "file:///etc/passwd"},
           {"akce": 5, "nazev": None, "id": {"a": 1}, "ids": "x", "prirazeni": "x", "kluby": 5, "data": 7}]
    padlo = []
    for c in cesty:
        for d in zle:
            k, b, _h = pozadavek(srv, "POST", c, json.dumps(d), hlavicky_aplikace())
            if k >= 500:
                padlo.append((c, d, b[:120]))
        for q in ("", "?id=../../x&nazev=../x&akce=..&soubor=../../nastaveni.txt&jmeno=%00&cesta=/etc/passwd"):
            k, b, _h = pozadavek(srv, "GET", c + q, hlavicky=hlavicky_aplikace(False))
            if k >= 500:
                padlo.append(("GET " + c + q, b[:120]))
    assert pozadavek(srv, "GET", "/api/stav", hlavicky=hlavicky_aplikace(False))[0] == 200
    import time as _t
    from popisky import kontrola as _K
    for _ in range(600):                      # úlohy spuštěné na pozadí musí doběhnout (neovlivní další testy)
        if not (server.ULOHA.bezi or server.SYNC.bezi or _K.PREPOCET["bezi"]):
            break
        _t.sleep(0.1)
    assert not padlo, "\n".join(str(p[0]) + "  " + str(p[-1][:100]) for p in padlo)
