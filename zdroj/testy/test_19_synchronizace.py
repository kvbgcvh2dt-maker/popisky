"""Sdílená databáze přes soukromý GitHub: dva fotografové, napodobené GitHub API (git data API)."""
import base64, hashlib, io, json, os, shutil, stat, time, zipfile
import pytest
from conftest import hlavicky_aplikace, N, DATA, DL, osoba
from popisky import synchronizace as Y
from popisky import sprava as S


# ------------------------------------------------------------------ falešný GitHub
class FalesnyGitHub:
    def __init__(self, soukromy=True):
        self.soukromy = soukromy
        self.bloby, self.stromy, self.commity = {}, {}, {}
        self.pozadavky = []
        self.pred_patch = None           # háček: simulace souběžného zápisu
        readme = self._blob(b"# databaze\n")
        t = self._strom({"README.md": readme})
        self.hlava = self._commit(t, [])

    def _sha(self, b):
        return hashlib.sha1(b).hexdigest()

    def _blob(self, data):
        s = self._sha(b"blob" + data)
        self.bloby[s] = data
        return s

    def _strom(self, soubory):
        s = self._sha(json.dumps(sorted(soubory.items())).encode() + os.urandom(4))
        self.stromy[s] = dict(soubory)
        return s

    def _commit(self, strom, rodice):
        s = self._sha(os.urandom(16))
        self.commity[s] = {"tree": strom, "parents": rodice}
        return s

    def __call__(self, metoda, cesta, data=None, raw=False):
        if not Y._klic():
            raise Y.ChybaSynchronizace("Chybí přístupový klíč ke sdílené databázi.")
        if Y._klic() == "spatny_klic_0000000000000":
            raise Y._chyba_http(401)
        self.pozadavky.append((metoda, cesta))
        r = "/repos/kolegove/popisky-databaze"
        if not cesta.startswith(r):
            raise Y._chyba_http(404)
        c = cesta[len(r):]
        if metoda == "GET" and c == "":
            return {"full_name": "kolegove/popisky-databaze", "private": self.soukromy, "default_branch": "main",
                    "permissions": {"push": True, "pull": True}}
        if metoda == "GET" and c == "/git/ref/heads/main":
            return {"object": {"sha": self.hlava}}
        if metoda == "GET" and c.startswith("/git/commits/"):
            return {"tree": {"sha": self.commity[c.split("/")[-1]]["tree"]}}
        if metoda == "GET" and c.startswith("/git/trees/"):
            sha = c.split("/")[-1].split("?")[0]
            return {"tree": [{"path": p, "type": "blob", "sha": s} for p, s in self.stromy[sha].items()]}
        if metoda == "GET" and c.startswith("/git/blobs/"):
            assert raw
            return self.bloby[c.split("/")[-1]]
        if metoda == "POST" and c == "/git/blobs":
            d = base64.b64decode(data["content"]) if data["encoding"] == "base64" else data["content"].encode()
            assert len(d) <= 100 * 1024 * 1024
            return {"sha": self._blob(d)}
        if metoda == "POST" and c == "/git/trees":
            soubory = dict(self.stromy[data["base_tree"]])
            for e in data["tree"]:
                if e["sha"] is None:
                    soubory.pop(e["path"], None)
                else:
                    soubory[e["path"]] = e["sha"]
            return {"sha": self._strom(soubory)}
        if metoda == "POST" and c == "/git/commits":
            return {"sha": self._commit(data["tree"], data["parents"])}
        if metoda == "PATCH" and c == "/git/refs/heads/main":
            if self.pred_patch:
                self.pred_patch(self)
            self.hlava = data["sha"]
            return {}
        raise AssertionError(f"neznámý požadavek {metoda} {cesta}")

    def soubory(self):
        return self.stromy[self.commity[self.hlava]["tree"]]

    def stahni_zip(self, clen):
        s = self.soubory()
        info = json.loads(self.bloby[s[f"clenove/{clen}/info.json"]])
        data = b"".join(self.bloby[s[f"clenove/{clen}/{c['nazev']}"]] for c in info["casti"])
        return zipfile.ZipFile(io.BytesIO(data)), info


SKLAD = N.KOREN.parent / "sync_fotografove"


def _uloz_jako(kdo):
    d = SKLAD / kdo
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    shutil.move(str(N.DATABAZE), d / "databaze")
    if Y.STAV.exists():
        shutil.move(str(Y.STAV), d / "sdileni.json")
    shutil.copy(N.NASTAVENI_SOUBOR, d / "nastaveni.txt")


def _nacti_jako(kdo):
    d = SKLAD / kdo
    shutil.rmtree(N.DATABAZE, ignore_errors=True)
    Y.STAV.unlink(missing_ok=True)
    shutil.move(str(d / "databaze"), N.DATABAZE)
    if (d / "sdileni.json").exists():
        Y.STAV.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d / "sdileni.json"), Y.STAV)
    shutil.copy(d / "nastaveni.txt", N.NASTAVENI_SOUBOR)


def _prepni(z, na):
    _uloz_jako(z)
    _nacti_jako(na)


def _osoby():
    return {o["jmeno"]: o for o in S.prehled()["osoby"]}


@pytest.fixture
def gh(monkeypatch):
    g = FalesnyGitHub()
    monkeypatch.setattr(Y, "_pozadavek", g)
    monkeypatch.setattr(Y.time, "sleep", lambda *_: None)
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
    yield g
    Y.uloz_klic("")
    shutil.rmtree(SKLAD, ignore_errors=True)


@pytest.fixture
def dva(gh):
    """Lukáš (Obama) a Petr (Biden + soupiska klubu)."""
    shutil.rmtree(SKLAD, ignore_errors=True)
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg", popis="prezident")
    _uloz_jako("lukas")
    N.vytvor_slozky()
    N.nastav_hodnotu("SDILENI_JMENO", "Petr Novák")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    S.vytvor_klub("HC Vítkovice Ridera")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "17"})
    _uloz_jako("petr")
    _nacti_jako("lukas")
    return gh


# ------------------------------------------------------------------ testy
def test_dva_fotografove_si_doplni_databaze(dva):
    hl = []
    r = Y.synchronizovat(hl.append)                     # Lukáš nahraje
    assert r["nahrano"] and not r["stazeno_od"]
    s = dva.soubory()
    assert "clenove/Lukáš Kaboň/info.json" in s and "clenove/Lukáš Kaboň/cast-001.bin" in s
    assert "README.md" in s                             # cizí soubory zůstávají

    _prepni("lukas", "petr")
    r = Y.synchronizovat(hl.append)                     # Petr stáhne Lukáše a nahraje sebe
    assert r["stazeno_od"] == ["Lukáš Kaboň"] and r["nove_osoby"] == 1 and r["nahrano"]
    assert {"Barack Obama", "Joe Biden", "Jan Novák"} <= set(_osoby())
    assert _osoby()["Barack Obama"]["popis"] == "prezident"
    z, info = dva.stahni_zip("Petr Novák")
    jmena = z.namelist()
    assert any(n.startswith("tvare/Politici/Joe Biden/") and n.endswith(".jpg") for n in jmena)
    # Obamovy fotky převzaté od Lukáše se zpátky NEPOSÍLAJÍ
    assert not any(n.startswith("tvare/Politici/Barack Obama/") and n.endswith(".jpg") for n in jmena)
    assert info["pocty"]["osob"] >= 1

    _prepni("petr", "lukas")
    r = Y.synchronizovat(hl.append)                     # Lukáš dostane Petra; sám nic nového nemá
    assert r["stazeno_od"] == ["Petr Novák"] and not r["nahrano"]
    assert {"Barack Obama", "Joe Biden", "Jan Novák"} <= set(_osoby())
    assert _osoby()["Jan Novák"]["klub"] == "HC Vítkovice Ridera"
    n_fotek = len(list((N.TVARE / "Politici" / "Barack Obama").glob("*.jpg")))
    assert n_fotek == 2                                  # nic se nezdvojilo

    r = Y.synchronizovat(hl.append)                     # nic nového nikde
    assert not r["stazeno_od"] and not r["nahrano"]
    assert any("nezměnila" in h for h in hl)


def test_zmena_vlastni_databaze_se_nahraje_znovu(dva):
    Y.synchronizovat(lambda *_: None)
    h1 = dva.hlava
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    r = Y.synchronizovat(lambda *_: None)
    assert r["nahrano"] and dva.hlava != h1
    z, _info = dva.stahni_zip("Lukáš Kaboň")
    assert any("Joe Biden" in n for n in z.namelist())
    assert dva.commity[dva.hlava]["parents"] == []      # historie se nehromadí


def test_verejny_repozitar_nic_nenahraje(dva):
    dva.soukromy = False
    with pytest.raises(Y.ChybaSynchronizace, match="VEŘEJNÝ"):
        Y.synchronizovat(lambda *_: None)
    assert not any(m == "POST" for m, _c in dva.pozadavky)
    assert "clenove/Lukáš Kaboň/info.json" not in dva.soubory()


def test_vice_casti_a_poskozena_cast(dva, monkeypatch):
    monkeypatch.setattr(Y, "CAST", 40_000)
    Y.synchronizovat(lambda *_: None)
    casti = [k for k in dva.soubory() if k.startswith("clenove/Lukáš Kaboň/cast-")]
    assert len(casti) >= 2
    _prepni("lukas", "petr")
    # poškození jedné části → přeskočit, nic nesloučit
    s = dva.soubory()
    dva.bloby[s[sorted(casti)[0]]] = b"rozbite"
    hl = []
    r = Y.synchronizovat(hl.append)
    assert not r["stazeno_od"] and "Barack Obama" not in _osoby()
    assert any("neúplná data" in h for h in hl)


def test_zmenseni_poctu_casti_smaze_stare(dva, monkeypatch):
    monkeypatch.setattr(Y, "CAST", 40_000)
    Y.synchronizovat(lambda *_: None)
    pred = [k for k in dva.soubory() if k.startswith("clenove/Lukáš Kaboň/")]
    monkeypatch.setattr(Y, "CAST", 30 * 1024 * 1024)
    Y.synchronizovat(lambda *_: None, vynutit=True)
    po = sorted(k for k in dva.soubory() if k.startswith("clenove/Lukáš Kaboň/"))
    assert len(pred) > len(po) and po == ["clenove/Lukáš Kaboň/cast-001.bin", "clenove/Lukáš Kaboň/info.json"]


def test_soubezny_zapis_se_zopakuje(dva):
    Y.synchronizovat(lambda *_: None)
    _prepni("lukas", "petr")
    poprve = {"ano": True}
    hlavy = []

    def jiny_kolega(g):
        hlavy.append(g.hlava)

    # simulace: mezi vytvořením commitu a zápisem reference někdo nahrál
    puvodni = Y._hlava
    pocet = {"n": 0}

    def hlava(repo, vetev):
        pocet["n"] += 1
        h = puvodni(repo, vetev)
        if poprve["ano"] and pocet["n"] >= 3:
            poprve["ano"] = False
            t = dva.commity[dva.hlava]["tree"]
            dva.hlava = dva._commit(t, [])           # cizí commit
        return h
    Y._hlava = hlava
    try:
        r = Y.synchronizovat(lambda *_: None)
    finally:
        Y._hlava = puvodni
    assert r["nahrano"]
    s = dva.soubory()
    assert "clenove/Lukáš Kaboň/info.json" in s and "clenove/Petr Novák/info.json" in s


def test_klic_je_chraneny_a_neunika(gh):
    assert stat.S_IMODE(Y.KLIC.stat().st_mode) == 0o600
    with pytest.raises(Y.ChybaSynchronizace):
        Y.uloz_klic("tohle není klíč")
    from popisky import server
    info = server._sdileni_info()
    assert info["ma_klic"] and "TESTOVACI" not in json.dumps(info)


def test_spatny_klic_a_chybejici_jmeno(gh):
    N.nastav_hodnotu("SDILENI_JMENO", "")
    with pytest.raises(Y.ChybaSynchronizace, match="jméno"):
        Y.synchronizovat(lambda *_: None)
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš")
    Y.uloz_klic("spatny_klic_0000000000000")
    with pytest.raises(Y.ChybaSynchronizace, match="vypršela"):
        Y.synchronizovat(lambda *_: None)


def test_automatika_jen_jednou_za_interval(dva):
    """interval stahování (15 min)"""
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    assert Y.je_cas()
    assert Y.automaticky() is not None
    assert not Y.je_cas() and Y.automaticky() is None
    N.nastav_hodnotu("SDILENI_AUTO", "ne")
    s = Y.nacti_stav(); s["posledni_pokus"] = 0; Y._uloz_stav(s)
    assert not Y.je_cas()


def test_api_serveru(dva):
    import threading, urllib.request
    from popisky import server
    srv, port = server.spust_server(0)
    url = f"http://127.0.0.1:{port}"

    def post(c, d):
        req = urllib.request.Request(url + c, data=json.dumps(d).encode(), headers=hlavicky_aplikace())
        try:
            return json.loads(urllib.request.urlopen(req).read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
    r = post("/api/sdileni/nastaveni", {"repo": "https://github.com/kolegove/popisky-databaze", "jmeno": "Lukáš Kaboň", "auto": True})
    assert r["repo"] == "kolegove/popisky-databaze" and r["ma_klic"]
    assert "chyba" in post("/api/sdileni/nastaveni", {"repo": "spatne repo", "jmeno": "x"})
    r = post("/api/sdileni/overit", {})
    assert r["ok"] and r["clenove"] == []
    assert post("/api/sdileni/spustit", {})["ok"]
    for _ in range(100):
        i = json.loads(urllib.request.urlopen(urllib.request.Request(url + "/api/sdileni", headers=hlavicky_aplikace(False))).read())
        if not i["bezi"]:
            break
        time.sleep(0.1)
    assert i["vysledek"]["nahrano"] and not i["chyba"]
    r = post("/api/sdileni/overit", {})
    assert [c["jmeno"] for c in r["clenove"]] == ["Lukáš Kaboň"]
    r = post("/api/sdileni/odpojit", {})
    assert not r["ma_klic"] and not Y.KLIC.exists()
    srv.shutdown()


def test_kolega_bez_vlastnich_tvari_nic_nenahraje(dva):
    Y.synchronizovat(lambda *_: None)
    _prepni("lukas", "petr")
    shutil.rmtree(N.DATABAZE); N.vytvor_slozky()          # Petr zatím nemá nic
    hl = []
    r = Y.synchronizovat(hl.append)
    assert r["stazeno_od"] == ["Lukáš Kaboň"] and not r["nahrano"]
    assert "clenove/Petr Novák/info.json" not in dva.soubory()
