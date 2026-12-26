"""Audit 10 M (25. 12. 2026): správa z mobilu – celý průchod na iPhonu (WebKit, 390×844, dotyk) proti falešnému
GitHubu: propojení z QR odkazu, každá záložka a každá akce až k provedení u kolegy; jména z macOS (NFD),
jmenovci se závorkou, římské číslice, návrhy kolegů, hlášení, vrácení opravy, výpadek sítě, odvolaný klíč,
dotykové cíle, přetékání, 1300 osob a escapování jmen."""
import json, re, time, unicodedata
import pytest
from conftest import N, DATA, osoba, KOPIE
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, mobil as M
from popisky.databaze import cti_info
from test_26_spravci_opravy import svet, _prepni, _sync, _lide   # noqa: F401
from test_33_mobilni_sprava import _do_repa, _spravce
from test_34_mobil_stranka import _github_pro_prohlizec, web    # noqa: F401

STRANKA = KOPIE / "mobil_sprava" / "index.html"
XSS = "Jan <img src=x onerror=window.__xss=1> Bomba"


def _iphone(p, prohlizec="webkit"):
    b = getattr(p, prohlizec).launch()
    ctx = b.new_context(**p.devices["iPhone 13"])
    return b, ctx


def _otevri(ctx, g, web, odkaz, chyby, logy=None):
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    pg.on("pageerror", lambda e: chyby.append(str(e)))
    if logy is not None:
        pg.on("console", lambda m: logy.append(m.text))
    pg.route("https://api.github.com/**", _github_pro_prohlizec(g))
    pg.goto(web + "#" + odkaz.split("#", 1)[1])
    pg.wait_for_selector(".cislo b")
    return pg


def _bez_toastu(pg):
    pg.evaluate("()=>{const t=document.querySelector('#toast'); t.classList.remove('on'); t.textContent=''}")


def _odeslat(pg, sel):
    _bez_toastu(pg)
    pg.tap(sel)
    pg.wait_for_selector("#toast.on", state="attached")
    t = pg.text_content("#toast")
    assert "Odesláno" in t, t
    pg.wait_for_selector("#sheet:not(.on)", state="attached")
    _bez_toastu(pg)


def _priprav(g):
    _spravce(g)
    osoba(unicodedata.normalize("NFD", "Vít Rakušan"), "Politici", DATA / "obama2.jpg", popis="ministr vnitra")
    osoba("Karel IV", "Politici", DATA / "alex-lacamoire.png")
    osoba("Jan Novák (ml.)", "Politici", DATA / "obama_small.jpg")
    osoba("Jan Novák (st.)", "Politici", DATA / "two_people.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Jakub Lev", "Hokej", DATA / "obama_small.jpg")
    osoba("Petr Kos", "Hokej", DATA / "obama2.jpg")
    S._zapis_soupisku("HC Test", [("17", "Jakub Lev", ""), ("9", "Petr Kos", "")])
    osoba(XSS, "Politici", DATA / "biden.jpg")
    S.uloz_osobu("Andrej Babis", {"strana": "ANO"}, cast=["strana"])
    _sync()
    _prepni("lukas", "petr"); _sync()
    osoba("Vít Rakušan", "Politici", DATA / "obama2.jpg")               # z klávesnice (NFC)
    osoba("Barak Obama", "Politici", DATA / "obama.jpg")                # překlep
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš", "strana": "Ano"}, cast=["jmeno", "strana"])
    S.uloz_osobu("Joe Biden", {"jmeno": "Joseph Biden"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joseph Biden"}) == "navrh"
    _sync()
    _prepni("petr", "lukas"); _sync()
    # starší kolega se stranou napsanou jinak (Popisky na Macu stranu při slučování sjednotí, v přehledu ale zůstane)
    _do_repa(g, "clenove/Ota Starý/info.json", {"casti": [], "otisk": "x", "datum": "2026-12-20 10:00", "verze_programu": "2.8.0",
             "osoby": [{"j": "Andrej Babis", "s": "Politici", "f": 1, "t": "Ano"}]})
    # hlášení problému od kolegy (jen metadata; zip se na mobil nestahuje)
    _do_repa(g, "hlaseni/20261224T101500-abcdef0123456789.json", {"id": "abcdef0123456789", "kdo": "Eva Malá",
             "kdy": "2026-12-24T10:15:00", "verze": "2.9.0", "popis": "Nejde <b>uložit</b> hráče", "velikost": 1200000, "soubor": "d.zip"})


def test_cely_pruchod_na_iphonu(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _priprav(g)
    odkaz = M.propojit()["odkaz"]
    par_k = json.loads(__import__("base64").urlsafe_b64decode(odkaz.split("#p=")[1] + "==="))
    chyby, logy = [], []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby, logy)
        # ---- Kontrola: žádné falešné nálezy (NFD z macOS, římské číslice, jmenovci se závorkou)
        pg.tap("nav button[data-v=kontrola]"); pg.wait_for_selector("[data-i]")
        txt = pg.text_content("#obsah")
        assert "Vít Rakušan / Vít Rakušan" not in txt and "Rakušan" not in txt.split("Chybí funkce")[0], txt
        assert "Karel Iv" not in txt, txt
        assert "(ml.)" not in txt.split("Chybí funkce")[0], txt
        assert "Barack Obama" in txt and "Andrej Babis / Andrej Babiš" in txt.replace("Andrej Babiš / Andrej Babis", "Andrej Babis / Andrej Babiš")
        # ---- Je to stejný člověk? → sloučit
        pg.locator("[data-i]", has_text="Barak Obama").first.tap()
        pg.wait_for_selector("#vOk")
        pg.locator(".vyber label", has_text="Barack Obama").tap()
        _odeslat(pg, "#vOk")
        # ---- Jak se píše správně?
        pg.locator("[data-i]", has_text="Různý zápis jména").first.tap()
        pg.fill("#vJ", "Andrej Babiš")
        _odeslat(pg, "#vOk")
        # ---- sjednotit stranu
        pg.locator("[data-i]", has_text="Strana napsaná různě").first.tap()
        pg.locator(".vyber label").filter(has_text=re.compile("^ANO$")).tap()
        _odeslat(pg, "#vOk")
        # ---- Osoby: hledání bez diakritiky, úprava všech polí (funkce, jméno v jazyce, číslo dresu)
        pg.tap("nav button[data-v=osoby]"); pg.wait_for_selector("#hledat")
        pole = pg.evaluate_handle("document.querySelector('#hledat')")
        pg.type("#hledat", "rakusan", delay=20); pg.wait_for_timeout(300)
        assert pg.evaluate("e=>e===document.querySelector('#hledat')", pole), "pole hledání se při psaní vyměnilo"
        assert pg.locator("#seznam [data-o]").count() == 1
        pg.locator("#seznam [data-o]").first.tap(); pg.wait_for_selector("#dUpr")
        pg.tap("#dUpr"); pg.wait_for_selector("[data-pj=hu]")
        pg.fill("input[data-j=en]", "Minister of the Interior")
        pg.fill("input[data-pj=hu]", "Rakušan Vít")
        _odeslat(pg, "#uOk")
        pg.fill("#hledat", "jakub"); pg.wait_for_timeout(300)
        pg.locator("#seznam [data-o]").first.tap(); pg.wait_for_selector("#dUpr")
        pg.tap("#dUpr"); pg.wait_for_selector("#uC")
        pg.fill("#uC", "9"); _bez_toastu(pg); pg.tap("#uOk"); pg.wait_for_selector("#toast.on", state="attached")
        assert "Petr Kos" in pg.text_content("#toast")                     # obsazené číslo se nepošle
        pg.fill("#uC", "71")
        _odeslat(pg, "#uOk")
        # ---- přejmenovat, smazat (dvojí klepnutí = jeden návrh)
        pg.fill("#hledat", "karel"); pg.wait_for_timeout(300)
        pg.locator("#seznam [data-o]").first.tap(); pg.wait_for_selector("#dSm")
        pg.tap("#dSm"); pg.wait_for_selector("#mOk")
        _bez_toastu(pg); pg.evaluate("()=>{const b=document.querySelector('#mOk'); b.click(); b.click()}")
        pg.wait_for_selector("#toast.on", state="attached"); pg.wait_for_selector("#sheet:not(.on)", state="attached")
        # ---- návrh kolegy: schválit z mobilu
        pg.tap("nav button[data-v=prehled]"); pg.wait_for_selector("#navrhyKolegu")
        assert "Joe Biden → Joseph Biden" in pg.text_content("#navrhyKolegu")
        assert "Nejde <b>uložit</b> hráče" in pg.text_content("#obsah")      # hlášení, escapované
        pg.locator("[data-h]").first.tap(); pg.wait_for_selector("#hZ"); pg.tap("#hZ")
        pg.locator("#navrhyKolegu [data-n]").first.tap(); pg.wait_for_selector("#nOk")
        _odeslat(pg, "#nOk")
        assert "čeká na Mac" in pg.text_content("#navrhyKolegu")
        # ---- Opravy: moje návrhy čekají
        pg.tap("nav button[data-v=historie]"); pg.wait_for_selector(".tag.w")
        assert pg.evaluate("window.__xss") is None
        assert pg.locator("img").count() == 0
        b.close()
    assert not chyby, chyby
    assert not any(par_k["t"] in x or par_k["k"] in x for x in logy)
    navrhy = [json.loads(g.bloby[s]) for k, s in g.soubory().items() if k.startswith("navrhy/") and "mobil" in json.loads(g.bloby[s])]
    assert sum(n["typ"] == "smazat_osobu" for n in navrhy) == 1, [n["typ"] for n in navrhy]
    assert all(set(n) == {"id", "typ", "data", "kdo", "kdy", "mobil"} for n in navrhy)
    # NFC: mobil neposílá „přejmenování“ NFD → NFC (jedna osoba)
    assert not any(n["typ"] == "prejmenovat" and "Rakuš" in json.dumps(n["data"], ensure_ascii=False) for n in navrhy)
    # ---- Mac správce: ověří HMAC, podepíše, rozešle
    hl = []
    Y.synchronizovat(hl.append, vynutit=True)
    lide = _lide()
    print(hl)
    assert "Andrej Babiš" in lide and "Andrej Babis" not in lide, lide
    assert "Barak Obama" not in lide and "Barack Obama" in lide
    assert "Joseph Biden" in lide and "Joe Biden" not in lide
    assert "Karel IV" not in lide
    assert not any(k.startswith("navrhy/") for k in g.soubory()), [k for k in g.soubory() if k.startswith("navrhy/")]
    # ---- kolega
    _prepni("lukas", "eva"); _sync()
    lide = _lide()
    assert {"Andrej Babiš", "Barack Obama", "Joseph Biden"} <= lide and "Karel IV" not in lide and "Barak Obama" not in lide
    info = cti_info(S._slozka_osoby("Vít Rakušan"))
    assert info["popisy"].get("en") == "Minister of the Interior" and info["jmena"].get("hu") == "Rakušan Vít", info
    assert cti_info(S._slozka_osoby("Andrej Babiš"))["strana"] == "ANO"
    assert any(c == "71" and j == "Jakub Lev" for c, j, _p in S._cti_soupisku("HC Test")), S._cti_soupisku("HC Test")
    _prepni("eva", "lukas")


def test_vraceni_opravy_z_mobilu(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    osoba("Karel IV", "Politici", DATA / "alex-lacamoire.png")
    _sync()
    _prepni("lukas", "eva"); _sync(); _prepni("eva", "lukas")
    S.smaz_osoby(["Karel IV"])
    assert O.zaznamenej("smazat_osobu", {"jmeno": "Karel IV"}) == "oprava"
    S.uloz_osobu("Joe Biden", {"jmeno": "Joe R. Biden"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joe R. Biden"}) == "oprava"
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "Karel IV" not in _lide() and "Joe R. Biden" in _lide()
    _prepni("eva", "lukas")
    odkaz = M.propojit()["odkaz"]
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        pg.tap("nav button[data-v=historie]")
        for co in ("Smazání Karel IV", "Přejmenování Joe Biden → Joe R. Biden"):
            pg.locator("[data-v]", has_text=co).first.tap(); pg.wait_for_selector("#rOk")
            _odeslat(pg, "#rOk")
        b.close()
    assert not chyby, chyby
    _sync(); _sync()
    assert "Karel IV" in _lide() and "Joe Biden" in _lide() and "Joe R. Biden" not in _lide()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "Karel IV" in _lide() and "Joe Biden" in _lide() and "Joe R. Biden" not in _lide(), _lide()


def _rozmery(pg):
    """Viditelné ovládací prvky menší než 44 px, písmo polí pod 16 px (iOS zoom) a vodorovné přetečení."""
    return pg.evaluate("""()=>{const male=[],pismo=[];
      for(const e of document.querySelectorAll('button,input,select,.vyber label,[data-o],[data-i],[data-n],[data-h]')){
        const r=e.getBoundingClientRect(); if(!r.width||!r.height||getComputedStyle(e).visibility==='hidden')continue;
        if(e.closest('#sheet:not(.on)'))continue;
        if(e.type==='radio'){continue}
        if(r.height<43.5)male.push((e.id||e.textContent||e.tagName).trim().slice(0,30)+':'+Math.round(r.height));
        if((e.tagName==='INPUT'||e.tagName==='SELECT')&&parseFloat(getComputedStyle(e).fontSize)<16)pismo.push(e.id)}
      return {male,pismo,sirka:document.documentElement.scrollWidth,sheet:(document.querySelector('#sheet.on .in')||{scrollWidth:0}).scrollWidth}}""")


def test_maly_displej_dotykove_cile_a_pretekani(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    osoba("Maximilián Alexandr Konstantin Ferdinand Hohenzollern-Sigmaringen von Habsburg", "Politici", DATA / "obama.jpg",
          popis="předseda Mezinárodní komise pro velmi dlouhé názvy funkcí a institucí", strana="Strana_bez_mezer_s_velmi_dlouhym_nazvem_ktery_se_nevejde")
    osoba("jan novák", "Politici", DATA / "biden.jpg")
    _sync()
    odkaz = M.propojit()["odkaz"]
    chyby, nalezy = [], {}
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        for v in ("prehled", "osoby", "kontrola", "historie"):
            pg.tap(f"nav button[data-v={v}]"); pg.wait_for_timeout(200)
            nalezy[v] = _rozmery(pg)
        pg.tap("nav button[data-v=osoby]"); pg.locator("#seznam [data-o]").first.tap(); pg.wait_for_selector("#dUpr")
        nalezy["detail"] = _rozmery(pg)
        pg.tap("#dUpr"); pg.wait_for_selector("#uOk"); nalezy["upravit"] = _rozmery(pg)
        pg.tap("nav button[data-v=kontrola]") if False else None
        pg.evaluate("()=>{document.querySelector('#sheet').classList.remove('on')}")
        pg.tap("nav button[data-v=kontrola]"); pg.locator("[data-i]").first.tap(); pg.wait_for_selector("#sheet.on")
        nalezy["oprava"] = _rozmery(pg)
        b.close()
    assert not chyby, chyby
    for k, n in nalezy.items():
        assert not n["male"], (k, n["male"])
        assert not n["pismo"], (k, n["pismo"])
        assert n["sirka"] <= 390 and n["sheet"] <= 390, (k, n)


def test_vypadek_site_a_odvolany_klic(svet, web):
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    osoba("jan novák", "Politici", DATA / "biden.jpg")
    _sync()
    odkaz = M.propojit()["odkaz"]
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = _otevri(ctx, g, web, odkaz, chyby)
        # offline: data zůstanou, odeslání řekne česky, co se děje
        pg.unroute("https://api.github.com/**")
        pg.route("https://api.github.com/**", lambda r: r.abort("internetdisconnected"))
        pg.tap("nav button[data-v=kontrola]"); pg.locator("[data-i]").first.tap(); pg.wait_for_selector("#pOk")
        _bez_toastu(pg); pg.tap("#pOk"); pg.wait_for_selector("#toast.on", state="attached")
        t = pg.text_content("#toast")
        assert "připoj" in t.lower(), t
        assert not pg.is_disabled("#pOk")                                   # jde zkusit znovu
        # odvolaný klíč (401) a klíč bez práva zápisu (403)
        for kod, cekam in ((401, "propoj mobil znovu"), (403, "oprávnění")):
            pg.unroute("https://api.github.com/**")
            pg.route("https://api.github.com/**", (lambda k: lambda r: r.fulfill(status=k, body="{}", headers={"Access-Control-Allow-Origin": "*"}))(kod))
            _bez_toastu(pg)
            pg.tap("#pOk"); pg.wait_for_selector("#toast.on", state="attached")
            assert cekam in pg.text_content("#toast"), pg.text_content("#toast")
        b.close()
    assert not chyby, chyby
    assert not any(k.startswith("navrhy/") for k in g.soubory())


def test_1300_osob(svet, web):
    """Velká databáze: kontrola a hledání (s diakritikou i bez) musí být na telefonu rychlé."""
    from playwright.sync_api import sync_playwright
    g = svet
    _spravce(g)
    jmena = ["Jan", "Petr", "Tomáš", "Lukáš", "Jiří", "Martin", "Ondřej", "Vít", "Šimon", "Zdeněk"]
    prijmeni = ["Novák", "Dvořák", "Černý", "Procházka", "Kučera", "Veselý", "Horák", "Němec", "Pokorný", "Marek",
                "Pospíšil", "Hájek", "Jelínek", "Král", "Růžička", "Beneš", "Fiala", "Sedláček", "Doležal", "Zeman"]
    osoby = []
    for i in range(1300):
        j = f"{jmena[i % 10]} {prijmeni[(i // 10) % 20]}{'' if i < 200 else ' ' + chr(65 + i % 26) + 'x' * (i % 7) + str(i)}"
        osoby.append({"j": j, "s": "Hokej" if i % 3 else "Politici", "f": 2, "t": "ANO" if i % 5 == 0 else "", "p": {"cs": "poslanec"} if i % 4 == 0 else {}, "n": {}})
    _do_repa(g, "clenove/Petr Novák/info.json", {"casti": [], "otisk": "x", "datum": "2026-12-24 10:00", "verze_programu": "2.9.0", "osoby": osoby})
    odkaz = M.propojit()["odkaz"]
    chyby = []
    with sync_playwright() as p:
        b, ctx = _iphone(p)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _github_pro_prohlizec(g))
        t0 = time.time()
        pg.goto(web + "#" + odkaz.split("#", 1)[1]); pg.wait_for_selector(".cislo b", timeout=30000)
        nacteni = time.time() - t0
        ms = pg.evaluate("()=>{const t=performance.now(); for(let i=0;i<3;i++)document.querySelector('nav button[data-v=kontrola]').click(); return (performance.now()-t)/3}")
        pg.tap("nav button[data-v=osoby]"); pg.wait_for_selector("#hledat")
        pg.type("#hledat", "Ruzicka", delay=30); pg.wait_for_timeout(400)
        bez = pg.locator("#seznam [data-o]").count()
        pg.fill("#hledat", "Růžička"); pg.wait_for_timeout(400)
        s = pg.locator("#seznam [data-o]").count()
        b.close()
    assert not chyby, chyby
    assert bez == s and bez > 10, (bez, s)
    assert nacteni < 8 and ms < 400, (nacteni, ms)


def test_stranka_staticky():
    """Odpovědi GitHub API se nesmí brát z mezipaměti prohlížeče (GitHub posílá max-age=60): druhá oprava
    do minuty by jinak stavěla na staré hlavě větve a čtyřikrát skončila „zapisuje někdo jiný“.
    Stránka nic neloguje a jinam než do navrhy/ nezapisuje."""
    t = STRANKA.read_text(encoding="utf-8")
    js = re.search(r"<script>(.*)</script>", t, re.S).group(1)
    assert 'cache:"no-store"' in js
    assert "console." not in js
    assert re.findall(r"path:`([^`$]*)", js) == ["navrhy/"]
    assert js.count('method:"PATCH"') == 1 and "force:false" in js and 'method:"DELETE"' not in js and 'method:"PUT"' not in js
