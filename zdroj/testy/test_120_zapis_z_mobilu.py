"""Zápis o utkání z mobilu: telefon → zašifrovaná zásilka v soukromém repozitáři → přečtená soupiska na Macu."""
import base64, functools, http.server, json, os, shutil, threading
import pytest
from conftest import N, DATA, KOPIE
from popisky import mobil as M, server, spravci as SP, synchronizace as Y, zapis_mobil as ZM
from test_26_spravci_opravy import svet, _sync   # noqa: F401
from test_33_mobilni_sprava import _spravce

DB, SCHRANKA = "kolegove/popisky-databaze", "kolegove/popisky-zapisy"
TOKEN = "github_pat_JEN_ZAPISY_1234567890"


class GitHub:
    """Falešný GitHub: databáze (test_19) + repozitář pro zápisy; v obou umí větve a hlídá, který klíč kam smí."""
    def __init__(self, g):
        self.g, self.vetve = g, {DB: {}, SCHRANKA: {}}
        self.soukromy, self.prazdny, self.siroky, self.vypadek = True, False, False, None

    def __call__(self, metoda, cesta, data=None, raw=False, klic=None):
        if self.vypadek and self.vypadek in f"{metoda} {cesta}":
            raise Y.ChybaSynchronizace("výpadek sítě")
        repo = "/".join(cesta.split("/")[2:4])
        c = cesta[len(f"/repos/{repo}"):]
        smi = {None: [DB], TOKEN: [SCHRANKA] + ([DB] if self.siroky else [])}.get(klic, [])
        if repo not in smi:
            raise Y._chyba_http(404)
        v = self.vetve[repo]
        if c == "" and repo == SCHRANKA:
            return {"full_name": repo, "private": self.soukromy, "default_branch": "main", "permissions": {"push": True}}
        if "/git/" in c and self.prazdny and repo == SCHRANKA:
            raise Y._chyba_http(409)
        if metoda == "PUT" and c == "/contents/README.md":
            self.prazdny = False
            return {}
        if metoda == "GET" and c.startswith("/git/matching-refs/"):
            p = "refs/" + c.split("/git/matching-refs/")[1]
            return [{"ref": k, "object": {"sha": s}} for k, s in v.items() if k.startswith(p)]
        if metoda == "POST" and c == "/git/refs":
            if data["ref"] in v:
                raise Y._chyba_http(422)
            v[data["ref"]] = data["sha"]
            return {}
        if metoda == "PATCH" and c.startswith("/git/refs/heads/zapis-mac/"):
            v["refs/" + c.split("/git/refs/")[1]] = data["sha"]
            return {}
        if metoda == "GET" and c.startswith("/git/blobs/") and not raw:
            return {"content": base64.encodebytes(self.g.bloby[c.split("/")[-1]]).decode(), "encoding": "base64"}
        if metoda == "DELETE" and c.startswith("/git/refs/"):
            del v["refs/" + c.split("/git/refs/")[1]]
            return {}
        if metoda == "POST" and c == "/git/blobs" and data["encoding"] == "utf-8":
            return {"sha": self.g._blob(data["content"].encode())}
        if metoda == "POST" and c == "/git/trees" and "base_tree" not in data:
            return {"sha": self.g._strom({e["path"]: e["sha"] for e in data["tree"]})}
        return self.g(metoda, f"/repos/{DB}{c}", data, raw=raw)


    def zasilky(self, repo=SCHRANKA):
        return [k for k in self.vetve[repo] if k.startswith("refs/heads/zapis/")]


@pytest.fixture
def gh(svet, monkeypatch):   # noqa: F811
    x = GitHub(svet)
    monkeypatch.setattr(Y, "_pozadavek", x)
    return x


@pytest.fixture
def web():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(KOPIE / "mobil_sprava"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://localhost:{srv.server_address[1]}/"
    srv.shutdown()


def zasilka(gh, repo, tajemstvi, soubory, zid=None, jiny=None):
    """Totéž, co dělá zapis.html."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    zid = zid or os.urandom(8).hex()
    h = json.dumps({"kdy": 1, "soubory": [len(s) for s in soubory]}).encode()
    iv = os.urandom(12)
    b = iv + AESGCM(ZM._odvozeny(jiny or tajemstvi, "popisky-zapis-sifra-1")).encrypt(
        iv, len(h).to_bytes(4, "big") + h + b"".join(soubory), f"popisky-zapis|{zid}".encode())
    g = gh.g
    ref = f"refs/heads/zapis/{ZM.id_schranky(tajemstvi)}/{zid}"
    gh.vetve[repo][ref] = g._commit(g._strom({"zapis.bin": g._blob(b)}), [])
    return zid


def _kolega(gh, monkeypatch):
    """Správce zapne schránku, kolega ji dostane synchronizací a propojí svůj telefon."""
    _spravce(gh.g)
    ZM.nastav_schranku(SCHRANKA, TOKEN)
    _sync()
    ZM.SCHRANKA.unlink()
    ZM.STAV.update(zverejneno={}, aktivni=0.0)
    monkeypatch.setattr(SP, "jsem_spravce", lambda: False)
    assert ZM.schranka() is None
    _sync()
    assert ZM.schranka() == {"repo": SCHRANKA, "token": TOKEN}
    odkaz = ZM.propojit()["odkaz"]
    return odkaz, json.loads(M._z_b64u(odkaz.split("#z=")[1]))


def test_kolega_nema_v_mobilu_klic_k_databazi(gh, monkeypatch):
    odkaz, d = _kolega(gh, monkeypatch)
    assert odkaz.startswith(M.ADRESA + "zapis.html#z=")
    assert d["r"] == SCHRANKA and d["t"] == TOKEN and Y._klic() not in json.dumps(d) and DB not in json.dumps(d)
    assert ZM.SCHRANKA.stat().st_mode & 0o077 == 0
    assert "repo" not in {k for k, v in ZM.stav().items() if v} and TOKEN not in json.dumps(ZM.stav())


def test_schranka_odmitne_nebezpecne_nastaveni(gh):
    with pytest.raises(M.ChybaMobilu, match="správce"):
        ZM.nastav_schranku(SCHRANKA, TOKEN)
    _spravce(gh.g)
    with pytest.raises(M.ChybaMobilu, match="vlastní repozitář"):
        ZM.nastav_schranku(DB, TOKEN)
    gh.siroky = True
    with pytest.raises(M.ChybaMobilu, match="otevře i sdílenou databázi"):
        ZM.nastav_schranku(SCHRANKA, TOKEN)
    gh.siroky, gh.soukromy = False, False
    with pytest.raises(M.ChybaMobilu, match="VEŘEJNÝ"):
        ZM.nastav_schranku(SCHRANKA, TOKEN)
    gh.soukromy, gh.vypadek = True, f"GET /repos/{DB}"          # výpadek není důkaz, že klíč databázi neotevře
    with pytest.raises(M.ChybaMobilu, match="výpadek"):
        ZM.nastav_schranku(SCHRANKA, TOKEN)
    assert ZM.schranka() is None
    gh.vypadek, gh.prazdny = None, True
    ZM.nastav_schranku(SCHRANKA, TOKEN)
    assert not gh.prazdny and ZM.schranka()


def test_podvrzena_a_starsi_schranka_se_nepouzije(gh, monkeypatch):
    _kolega(gh, monkeypatch)
    d = json.loads(gh.g.bloby[gh.g.soubory()[ZM.SOUBOR_REPO]])
    prijmi = lambda x: ZM.prijmi_schranku({ZM.SOUBOR_REPO: x}, lambda e: e)
    prijmi({**d, "repo": "utocnik/past", "kdy": "2099-01-01T00:00:00"})
    assert ZM.schranka()["repo"] == SCHRANKA
    prijmi({**d, "kdy": "2000-01-01T00:00:00"})
    assert ZM.schranka()["repo"] == SCHRANKA
    N.nastav_hodnotu("SDILENI_REPO", "jiny/repozitar")          # jiná databáze = schránka té minulé neplatí
    assert ZM.schranka() is None


def test_prevzeti_precte_a_smaze_z_uloziste(gh, monkeypatch):
    _o, d = _kolega(gh, monkeypatch)
    t = M._z_b64u(d["k"])
    pdf = (DATA / "zapis_fotbal.pdf").read_bytes()
    cizi = zasilka(gh, SCHRANKA, b"c" * 32, [pdf])               # zásilka jiného kolegy
    zid = zasilka(gh, SCHRANKA, t, [pdf])
    assert not any(b"Teplice" in b or b"%PDF" in b for b in gh.g.bloby.values())
    gh.vypadek = "GET /repos/kolegove/popisky-zapisy/git/blobs"
    assert ZM.stahni() == 0 and len(gh.zasilky(SCHRANKA)) == 2 and ZM.STAV["chyba"]   # výpadek: nic se neztratí
    gh.vypadek = None
    assert ZM.stahni() == 1 and not ZM.STAV["chyba"]
    assert [k.split("/")[-1] for k in gh.zasilky()] == [cizi]
    z, = ZM.seznam()
    assert z["id"] == zid and "Teplice" in z["nazev"] and z["lidi"] >= 44
    # stejná zásilka vrácená do repozitáře (zopakování) se znovu neobjeví
    ZM.smaz(zid)
    zasilka(gh, SCHRANKA, t, [pdf], zid=zid)
    assert ZM.stahni() == 0 and ZM.seznam() == [] and len(gh.zasilky(SCHRANKA)) == 1


def test_poskozena_zasilka_se_ukaze_a_nic_nerozbije(gh, monkeypatch):
    _o, d = _kolega(gh, monkeypatch)
    t = M._z_b64u(d["k"])
    zasilka(gh, SCHRANKA, t, [b"%PDF"], jiny=b"x" * 32)
    zasilka(gh, SCHRANKA, t, [b"#!/bin/sh"])
    assert ZM.stahni() == 2
    assert [z["chyba"] for z in ZM.seznam()] == ["poskozeny"] * 2
    with pytest.raises(ValueError, match="poškozená"):
        ZM.slova(ZM.seznam()[0]["id"])
    for zle in ("../../databaze", "", None, "0" * 16):
        with pytest.raises(ValueError):
            ZM.smaz(zle)


def test_dve_strany_se_spoji(gh, monkeypatch):
    _o, d = _kolega(gh, monkeypatch)
    from popisky import zapis as ZA
    monkeypatch.setattr(ZA, "extrahuj_slova", lambda c: ([ZA._slovo(c.stem, 0, 0, 1, 1, 0)], "test"))
    foto = (DATA / "biden.jpg").read_bytes()
    zid = zasilka(gh, SCHRANKA, M._z_b64u(d["k"]), [foto, foto])
    ZM.stahni()
    assert [(s["t"], s["p"]) for s in ZM.slova(zid)[0]] == [("0", 0), ("1", 1)]
    import cv2, numpy as np
    jedna, obe = (cv2.imdecode(np.frombuffer(b, np.uint8), 1).shape for b in (ZA.nahled_zapisu(DATA / "biden.jpg"), ZM.nahled(zid)))
    assert obe == (2 * jedna[0], jedna[1], 3)


def _prohlizec_github(gh, chyba=lambda r: None):
    def obsluha(route):
        q = route.request
        klic = q.headers["authorization"].split()[-1]
        data = json.loads(q.post_data) if q.post_data else None
        if chyba(q):
            return route.abort()
        cors = {"Access-Control-Allow-Origin": "*"}
        try:
            v = gh(q.method, q.url.split("api.github.com", 1)[1], data, raw="raw" in q.headers.get("accept", ""),
                   klic=None if klic == Y._klic() else klic)
        except Exception as e:  # noqa: BLE001
            return route.fulfill(status=getattr(e, "kod", 500), body="{}", headers=cors)
        route.fulfill(status=200, body=bytes(v) if isinstance(v, (bytes, bytearray)) else json.dumps(v), headers=cors)
    return obsluha


@pytest.mark.skipif(not shutil.which("tesseract"), reason="bez OCR")
def test_cela_cesta_kolega_iphone(gh, monkeypatch, web):
    """Telefon (WebKit, iPhone): bez signálu zůstane zápis ve frontě, pak dorazí; na Macu ho kolega otevře a uloží."""
    from playwright.sync_api import sync_playwright
    monkeypatch.setattr("popisky.server._ukaz_soubor", lambda p: None)     # Finder jen na Macu
    odkaz, _d = _kolega(gh, monkeypatch)
    monkeypatch.setattr(server, "_zapisy_smycka", lambda *_: None)
    signal, chyby, snimky = {"je": False}, [], os.environ.get("SNIMKY")
    [N.nastav_hodnotu(k, "ano") for k in ("PRUVODCE_HOTOVO", "JAZYK_POPISKU_DOTAZ", "MOJE_DOTAZ", "SPRAVCE_OZNAMENO")]
    N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.webkit.launch()
            pg = b.new_context(**p.devices["iPhone 13"]).new_page()
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.route("https://api.github.com/**", _prohlizec_github(gh, lambda q: not signal["je"]))
            pg.goto(web + "zapis.html#" + odkaz.split("#")[1])
            pg.set_input_files("input[capture]", DATA / "zapis_hokej.jpg")
            pg.wait_for_selector(".strana img")
            if snimky:
                pg.screenshot(path=f"{snimky}/mobil-strana.png")
            pg.click("#odeslat"); pg.wait_for_selector("#znovu")
            assert not gh.zasilky()
            pg.reload(); pg.wait_for_selector("#znovu")             # fronta přežije zavření stránky
            signal["je"] = True
            pg.click("#znovu"); pg.wait_for_selector("text=Čeká na Mac")
            assert len(gh.zasilky(SCHRANKA)) == 1 and "Odesláno" in pg.inner_text("#hlaska")
            if snimky:
                pg.screenshot(path=f"{snimky}/mobil-odeslano.png")

            mac = p.chromium.launch()
            okno = mac.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2 if snimky else 1)
            okno.on("pageerror", lambda e: chyby.append(str(e)))
            okno.goto(f"http://127.0.0.1:{port}/"); okno.wait_for_timeout(600)
            okno.click('nav a[data-p="zapis"]')
            okno.wait_for_selector("[data-zmo]", timeout=120000)
            assert not gh.zasilky() and okno.locator("#badgeZapis.on").count() == 1
            if snimky:
                okno.wait_for_timeout(500); okno.screenshot(path=f"{snimky}/mac-ceka.png")
            okno.click("#zmTl"); okno.click("#zmUkaz"); okno.wait_for_selector("#zmQr svg")
            if snimky:
                okno.screenshot(path=f"{snimky}/mac-qr.png")
            okno.evaluate("zmNacti()"); okno.wait_for_timeout(300)
            assert okno.locator("#zmQr svg").count() == 1            # kontrola na pozadí QR kód nezavře
            okno.click("[data-zmo]"); okno.wait_for_selector("#zpTymy table")
            assert okno.evaluate("ZP.tymy[0].lide.length") >= 18 and okno.evaluate("ZP.nahled")
            okno.evaluate("()=>{ZP.tymy.forEach((tm,i)=>{tm.predpona='KZ'[i]; tm.lide=tm.lide.slice(0,3)}); zpKresli(); zpUloz(false)}")   # OCR na Linuxu čte čísla i dvakrát
            okno.wait_for_selector("[data-zmo]", state="detached")
            okno.wait_for_selector(".zp-hk", state="attached")               # historie se načítá až po uložení
            assert ZM.seznam() == [] and okno.evaluate("ZP_HIST.length") == 1
            ZM.stahni()
            pg.reload(); pg.wait_for_selector("#historie [data-h]")   # uložená soupiska je v mobilu v historii
            assert "Je na Macu" in pg.inner_text("#seznam") and not pg.locator("#kontrola").count()
            mac.close(); b.close()
    finally:
        srv.shutdown()
    assert not chyby, chyby


def test_kontrola_a_schvaleni_bez_pocitace(gh, monkeypatch, web):
    """V mobilu: přečtený zápis, oprava jména a čísla, odškrtnutí, schválení; Mac nahraje do databáze a historie je v mobilu."""
    from playwright.sync_api import sync_playwright
    from popisky import historie_soupisek as HS
    from popisky.databaze import Databaze
    odkaz, d = _kolega(gh, monkeypatch)
    snimky, chyby = os.environ.get("SNIMKY"), []
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_context(**p.devices["iPhone 13"]).new_page()
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _prohlizec_github(gh))
        pg.goto(web + "zapis.html#" + odkaz.split("#")[1])
        pg.set_input_files("input[multiple]", DATA / "zapis_fotbal.pdf")
        pg.click("#odeslat"); pg.wait_for_selector("text=Čeká na Mac")
        assert ZM.stahni() == 1
        videt = b"".join(gh.g.bloby.values())
        assert b"Trmal" not in videt and b"Teplice" not in videt        # v úložišti je všechno zašifrované
        pg.click("[data-k]", timeout=15000)                             # stránka si stav z Macu dočte sama
        if snimky:
            pg.screenshot(path=f"{snimky}/mobil-kontrola.png")
        radek = lambda c: pg.locator(".hrac", has=pg.locator(f'input.c[value="{c}"]'))
        jm = lambda: pg.eval_on_selector_all(".hrac .j", "x=>x.map(i=>i.value)")
        puvodni, k = jm(), [i for i, j in enumerate(jm()) if len(j.split()) == 2][0]
        otoc = lambda j: " ".join([j.split()[-1]] + j.split()[:-1])
        pg.locator(".hrac .pr").nth(k).click()                          # prohodit jen jednoho hráče
        assert jm() == [otoc(j) if i == k else j for i, j in enumerate(puvodni)]
        pg.click("#kProhod")                                            # celý tým: už prohozený se vrátí
        assert jm() == [j if i == k else otoc(j) for i, j in enumerate(puvodni)]
        pg.locator(".hrac .pr").nth(k).click(); pg.click("#kProhod"); assert jm() == puvodni
        radek("29").locator(".j").fill("Matouš Oprava")
        radek("17").locator(".c").fill("29"); pg.click("#kOk")          # stejné číslo dvakrát nejde schválit
        assert "29" in pg.inner_text("#hlaska") and pg.locator(".hrac.dup").count() == 2 and not gh.zasilky()
        pg.locator('.hrac[data-i]', has=pg.locator('input.c[value="17"]')).locator(".c").fill("77")
        radek("31").locator("input[type=checkbox]").uncheck()
        pg.click('[data-t="1"]'); pg.click('[data-t="0"]')              # přepnutí týmu úpravy nezahodí
        assert pg.locator(".hrac.vyp").count() >= 1
        pg.reload(); pg.click("[data-k]")                               # ani zavření stránky
        assert pg.locator('.j[value="Matouš Oprava"]').count() == 1
        pg.click("#kOk"); pg.wait_for_selector("text=Mac ukládá")
        assert len(gh.zasilky()) == 1 and ZM.seznam()
        assert ZM.stahni() == 0 and ZM.seznam() == [] and ZM.interval() < 60
        pg.reload(); pg.wait_for_selector("#historie [data-h]")
        assert "V databázi" in pg.inner_text("#historie") and "Uloženo" in pg.inner_text("#seznam")
        if snimky:
            pg.screenshot(path=f"{snimky}/mobil-hlavni.png", full_page=True)
        pg.click("[data-h]")
        assert "Matouš Oprava" in pg.inner_text("#kody")
        if snimky:
            pg.screenshot(path=f"{snimky}/mobil-historie.png")
        assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth")
        b.close()
    assert not chyby, chyby
    db = Databaze()
    cisla = {o["jmeno"]: o["cislo"] for o in HS.nacti(HS.seznam()[0]["id"])["tymy"][0]["lide"] if o["zahrnout"]}
    assert cisla["Matouš Oprava"] == "29" and cisla["John Auta"] == "77" and "Kryštof Lichtenberg" not in cisla
    assert HS.seznam()[0]["nahrano"] and db.najdi_klub("FK Teplice")
    assert "Matouš Oprava" in str(db.soupisky[db.najdi_klub("FK Teplice")])


def test_schvaleni_chyba_stare_a_zopakovane(gh, monkeypatch):
    import time
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from popisky import historie_soupisek as HS
    _o, d = _kolega(gh, monkeypatch)
    t = M._z_b64u(d["k"])
    zid = zasilka(gh, SCHRANKA, t, [(DATA / "zapis_fotbal.pdf").read_bytes()])
    ZM.stahni()

    def schval(tymy, kdy=None, sid=None):
        sid = sid or os.urandom(8).hex()
        h = json.dumps({"druh": "schvaleni", "kdy": (kdy or time.time()) * 1000, "zid": zid, "soubory": [], "data": {"tymy": tymy}}).encode()
        iv = os.urandom(12)
        b = iv + ZM._sifra(t).encrypt(iv, len(h).to_bytes(4, "big") + h, f"popisky-zapis|{sid}".encode())
        gh.vetve[SCHRANKA][f"refs/heads/zapis/{ZM.id_schranky(t)}/{sid}"] = gh.g._commit(gh.g._strom({"zapis.bin": gh.g._blob(b)}), [])
        ZM.stahni()
        return ZM._vysledky()[zid]
    tym = lambda *k: [{"klub": "FC Test", "predpona": "T", "lide": [{"kod": x, "jmeno": f"Hráč {i}", "zahrnout": True} for i, x in enumerate(k)]}]
    v = schval(tym("T1", "T1"))
    assert not v["ok"] and "T1" in v["text"] and ZM.seznam()                 # chyba: zápis dál čeká
    assert not schval("nesmysl")["ok"] and not schval([None])["ok"]
    assert "moc staré" in schval(tym("T1"), kdy=time.time() - 40 * 86400)["text"] and not HS.seznam()
    sid = "ab" * 8
    assert schval(tym("T1", "T2"), sid=sid)["ok"] and len(HS.seznam()) == 1 and not ZM.seznam()
    HS.smaz(HS.seznam()[0]["id"])
    schval(tym("T1", "T2"), sid=sid)                                         # zopakovaná zásilka se neprovede
    assert HS.seznam() == [] and not gh.zasilky()


def test_mobil_vidi_jen_svoje_a_zapisuje_se_jen_zmena(gh, monkeypatch):
    _o, d = _kolega(gh, monkeypatch)
    ZM.stahni()
    ref = f"refs/heads/zapis-mac/{ZM.id_schranky(M._z_b64u(d['k']))}"
    prvni = gh.vetve[SCHRANKA][ref]
    ZM.stahni()
    assert gh.vetve[SCHRANKA][ref] == prvni and list(gh.vetve[SCHRANKA]) == [ref]
    assert set(ZM.pro_mobil()) == {"format", "cekaji", "historie", "vysledky", "sporty"}


def test_spravce_posila_ze_sve_mobilni_spravy(gh, web):
    from playwright.sync_api import sync_playwright
    _spravce(gh.g)
    odkaz = M.propojit()["odkaz"]
    _sync()
    chyby = []
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_context(**p.devices["iPhone 13"]).new_page()
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _prohlizec_github(gh))
        pg.goto(web + "#" + odkaz.split("#")[1])
        pg.click("#zapis .radek"); pg.wait_for_selector("text=Zpět do správy")
        pg.set_input_files("input[multiple]", DATA / "zapis_fotbal.pdf")
        pg.click("#odeslat"); pg.wait_for_selector("text=Čeká na Mac")
        assert len(gh.zasilky(DB)) == 1
        assert ZM.stahni() == 1 and "Teplice" in ZM.seznam()[0]["nazev"] and not gh.zasilky(DB)
        b.close()
    assert not chyby, chyby


def test_spravce_zapne_a_vypne_v_okne(gh, monkeypatch):
    from playwright.sync_api import sync_playwright
    _spravce(gh.g)
    monkeypatch.setattr(server, "_zapisy_smycka", lambda *_: None)
    [N.nastav_hodnotu(k, "ano") for k in ("PRUVODCE_HOTOVO", "JAZYK_POPISKU_DOTAZ", "MOJE_DOTAZ", "SPRAVCE_OZNAMENO")]
    N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1360, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(600)
            pg.click('nav a[data-p="zapis"]'); pg.click("#zmTl"); pg.click("#zpMobObsah summary")
            pg.fill("#zmRepo", SCHRANKA); pg.fill("#zmToken", "github_pat_SPATNY_1234567890123")
            pg.click("#zmZapnout"); pg.wait_for_selector("#toast.on")
            assert pg.input_value("#zmRepo") == SCHRANKA and ZM.schranka() is None
            if os.environ.get("SNIMKY"):
                pg.screenshot(path=os.environ["SNIMKY"] + "/mac-spravce.png")
            pg.fill("#zmToken", TOKEN); pg.click("#zmZapnout"); pg.wait_for_selector("#zmVypnout")
            assert ZM.schranka() and TOKEN not in pg.content()
            pg.click("#zmVypnout"); pg.click("#dlg .btn.red"); pg.wait_for_selector("#zmZapnout", state="attached")
            assert ZM.schranka() is None
            b.close()
    finally:
        srv.shutdown()


def test_prestupy_schvalene_z_mobilu(gh, monkeypatch, web):
    """V mobilu: přehled přestupů, odškrtnutý a v mobilu nově poznaný hráč zůstanou v původním klubu, na Macu jde vrátit."""
    from playwright.sync_api import sync_playwright
    from popisky import historie_soupisek as HS, prestupy_zapis as PZ
    monkeypatch.setattr(PZ, "STARY_ZAPIS_DNI", 40000)                   # zkušební zápis je starý
    odkaz, d = _kolega(gh, monkeypatch)
    zasilka(gh, SCHRANKA, M._z_b64u(d["k"]), [(DATA / "zapis_fotbal.pdf").read_bytes()])
    ZM.stahni()
    tymy = ZM.pro_mobil()["cekaji"][0]["tymy"]
    lide = [(o["cislo"], o["jmeno"]) for o in tymy[0]["lide"] if o["cislo"]]
    klub = tymy[0]["klub"]
    jde, nejde, novy = lide[3][1], lide[4][1], "Karel Nečekaný"
    N.SOUPISKY.mkdir(parents=True, exist_ok=True)
    (N.SOUPISKY / "FC Minulý.csv").write_text(f"cislo;jmeno;post\n41;{jde};\n42;{nejde};\n43;{novy};\n" +
                                              "".join(f"{i};Jiný Hráč{i};\n" for i in range(1, 20)), encoding="utf-8")
    ZM.stahni()
    snimky, chyby = os.environ.get("SNIMKY"), []
    kluby = lambda j: {k: c for k, (c, _j) in PZ._clenstvi().get(N.normalizuj(j), {}).items()}
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_context(**p.devices["iPhone 13"]).new_page()
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _prohlizec_github(gh))
        pg.goto(web + "zapis.html#" + odkaz.split("#")[1])
        pg.click("[data-k]", timeout=15000)
        radek = lambda j: pg.locator(".prestup", has_text=j)
        assert pg.locator(".prestup").count() == 2 and f"FC Minulý 41 → {klub} {lide[3][0]}" in radek(jde).inner_text()
        assert radek(jde).locator("input").is_checked()
        if snimky:
            pg.screenshot(path=f"{snimky}/mobil-prestupy.png")
        radek(nejde).locator("input").uncheck()
        pg.locator(".hrac", has=pg.locator(f'input.c[value="{lide[3][0]}"]')).locator(".c").fill("88")
        assert f"{klub} 88" in radek(jde).inner_text()                  # číslo opravené v tabulce je hned i v přehledu
        pg.locator(".hrac", has=pg.locator(f'input.c[value="{lide[5][0]}"]')).locator(".j").fill(novy)
        pg.fill("#kKlub", "FC Opravený")
        assert "FC Opravený 88" in radek(jde).inner_text()
        pg.click("#kOk"); pg.wait_for_selector("text=Mac ukládá")
        ZM.stahni()
        v = list(ZM._vysledky().values())[-1]
        assert v["ok"] and v["hotovo"] == [jde] and sorted(v["nechano"]) == sorted([nejde, novy]), v
        assert kluby(jde) == {"FC Opravený": "88"} and kluby(nejde) == {"FC Minulý": "42"} and kluby(novy) == {"FC Minulý": "43"}
        assert nejde in str(HS.nacti(HS.seznam()[0]["id"])["tymy"])     # v kódech k zápasu je
        for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
            N.nastav_hodnotu(k, "ano")
        N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
        srv, port = server.spust_server(0)
        try:
            okno = b.new_page(viewport={"width": 1300, "height": 900})
            okno.on("pageerror", lambda e: chyby.append(str(e)))
            okno.goto(f"http://127.0.0.1:{port}/"); okno.wait_for_timeout(600)
            okno.click('nav a[data-p="zapis"]'); okno.click("#zmVratit")
            okno.wait_for_selector("#zpMobil", state="hidden")
        finally:
            srv.shutdown()
        assert kluby(jde) == {"FC Minulý": "41"}
        b.close()
    assert not chyby, chyby
