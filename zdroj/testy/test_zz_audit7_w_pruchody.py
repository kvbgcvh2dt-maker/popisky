"""Audit 7 W: uživatelské průchody (WebKit = jádro okna aplikace na Macu).

- dvojklik na „Načíst a rozpoznat“ spustil dvě souběžná zpracování stejné složky (server bral úlohu bez zámku),
- po spuštění aplikace Popsat fotky neukázal načtené fotky ani Další kroky (Popsat / Zrušit) – až po přepnutí stránky,
  a počítadlo hlásilo „0 Popsáno fotek“ vedle „4 načtené fotky“,
- Kontrola → „V pořádku (0)“ hlásila „Všechno je zkontrolované.“,
- „Kdo je to?“: dvakrát Enter / dvojklik = dvě uložení (druhé skončilo chybou 400),
- Upravit popisek: uložení pod názvem jiného existujícího popisku ho bez varování přepsalo,
- Upravit popisek: rozepsaný nový popisek zmizel po odskoku jinam a návratu přes menu,
- Soupiska ze zápisu: dvojklik na „Nahrát do databáze“ = dva importy.
"""
import json
import shutil
import threading
import time
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import server, sprava as S


def _webkit(pw):
    try:
        return pw.webkit.launch()
    except Exception:
        pytest.skip("WebKit pro Playwright není nainstalovaný")


def _stranka(b, port, w=1280):
    pg = b.new_page(viewport={"width": w, "height": 900})
    ch, req = [], []
    pg.on("pageerror", lambda e: ch.append(str(e)))
    pg.on("request", lambda r: req.append((r.url.split("/api/")[-1].split("?")[0], r.post_data or "")) if "/api/" in r.url else None)
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_timeout(900)
    return pg, ch, req


def _cekej(pg, vyraz, limit=60.0):
    konec = time.time() + limit
    while time.time() < konec:
        if pg.evaluate(f"()=>!!({vyraz})"):
            return True
        pg.wait_for_timeout(200)
    raise AssertionError("nedočkal jsem se: " + vyraz)


def _zaklad():
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg", strana="Demokraté")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    S.vytvor_klub("HC Vítkovice Ridera")
    S.vytvor_klub("HC Oceláři Třinec")
    akce("Zápas", popisek="Utkání, %DATUM%. [[Na snímku %JMENA%.]]",
         tymy=[("HC Vítkovice Ridera", ""), ("HC Oceláři Třinec", "")])
    akce("Politika", popisek="Jednání. [[Na snímku %JMENA%.]]")


# ------------------------------------------------------------------ server: úloha se bere atomicky
def test_dve_spusteni_naraz_jen_jedna_uloha(monkeypatch):
    _zaklad()
    for f in ("obama.jpg", "biden.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    puvodni = server._zapamatuj_vstup
    monkeypatch.setattr(server, "_zapamatuj_vstup", lambda c: (time.sleep(0.3), puvodni(c)))   # široké okno pro souběh
    spusteno = []
    puv_popis = server._popis_bez
    monkeypatch.setattr(server, "_popis_bez", lambda *a, **k: (spusteno.append(1), puv_popis(*a, **k)))
    srv, port = server.spust_server(0)
    try:
        kody = []

        def posli():
            rq = urllib.request.Request(f"http://127.0.0.1:{port}/api/spustit", method="POST", headers=hlavicky_aplikace(),
                                        data=json.dumps({"akce": "Politika", "vstup": str(N.VSTUP), "nanecisto": True}).encode())
            try:
                kody.append(urllib.request.urlopen(rq, timeout=30).status)
            except urllib.error.HTTPError as e:
                kody.append(e.code)
        vl = [threading.Thread(target=posli) for _ in range(2)]
        [v.start() for v in vl]
        [v.join() for v in vl]
        assert sorted(kody) == [200, 409], kody
        for _ in range(600):
            if not server.ULOHA.bezi:
                break
            time.sleep(0.1)
        assert len(spusteno) == 1
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ Popsat fotky
def test_dvojklik_nacist_jedno_spusteni_a_vysledky_po_startu():
    _zaklad()
    for f in ("obama.jpg", "biden.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.evaluate("()=>{const s=document.querySelector('#selAkce'); s.value='Politika'; s.onchange()}")
            pg.evaluate("()=>{const b=document.querySelector('#btnNacist'); b.click(); b.click()}")
            pg.wait_for_timeout(600)
            _cekej(pg, "!BEZI&&document.querySelector('#dalsiKroky').style.display!=='none'")
            assert [r for r in req if r[0] == "spustit"].__len__() == 1, req
            assert server.ULOHA.hotovo == 2
            # „aplikace se zavře a znovu otevře“ = nové okno
            pg2, ch2, _ = _stranka(b, port)
            _cekej(pg2, "document.querySelectorAll('#res .it').length===2", 10)
            assert pg2.evaluate("document.querySelector('#dalsiKroky').style.display") != "none"
            assert pg2.evaluate("document.querySelector('#dkPopsat').style.display") != "none"
            assert pg2.evaluate("document.querySelector('#sHot').textContent") == "2"
            assert pg2.evaluate("document.querySelector('#sHot + [data-t]').dataset.t") == "st_nacteno"
            assert not ch and not ch2, ch + ch2
            b.close()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ Kontrola
def _nacteno():
    from popisky.zpracovani import Popisovac
    a = N.nacti_akci(N.AKCE / "Politika.txt")
    shutil.copy(DATA / "hokej_lavicka.jpg", N.VSTUP / "lavicka.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "lavicka.jpg", znovu=True)
    finally:
        p.zavri()


def test_kontrola_prazdny_filtr_v_poradku_a_kdo_je_to_jednou():
    _zaklad()
    _nacteno()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(900)
            assert pg.evaluate("document.querySelector('#kFiltr a[data-f=ok]').textContent").endswith("(0)")
            pg.click("#kFiltr a[data-f=ok]")
            pg.wait_for_timeout(600)
            prazdne = pg.evaluate("document.querySelector('#kFotky .empty').textContent")
            assert "zkontrolované" not in prazdne, prazdne
            pg.click("#kFiltr a[data-f=kon]")
            pg.wait_for_timeout(600)
            pg.click("#kFotky .it")
            _cekej(pg, "document.querySelectorAll('#kFoto .ram').length>0", 10)
            pg.evaluate("document.querySelector('#kFoto .ram').click()")
            pg.wait_for_timeout(700)
            pg.fill("#kHledat", "Karel Testovaci")
            pg.wait_for_timeout(150)
            req.clear()
            pg.press("#kHledat", "Enter")
            pg.press("#kHledat", "Enter")
            pg.wait_for_timeout(2500)
            assert len([r for r in req if r[0] == "kontrola/uloz"]) == 1, req
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ Upravit popisek
def test_ulozit_pod_jmenem_jineho_popisku_se_zepta():
    _zaklad()
    puvodni = (N.AKCE / "Zápas.txt").read_text(encoding="utf-8")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.evaluate("novaAkce()")
            pg.wait_for_timeout(1000)
            pg.fill("#aNazev", "zápas")              # jiná velikost písmen = na Macu tentýž soubor
            pg.evaluate("aPopisekNastav('Jiný text %JMENA%',true)")
            pg.click("#p-akce .ak-akce .btn.pri")
            pg.wait_for_timeout(700)
            assert pg.evaluate("document.querySelector('#ovl').classList.contains('on')"), "chybí dotaz na přepsání"
            assert "Zápas" in pg.inner_text("#dlg")
            pg.click("#dlg .btns .btn:not(.red)")      # Zrušit
            pg.wait_for_timeout(500)
            assert (N.AKCE / "Zápas.txt").read_text(encoding="utf-8") == puvodni
            assert pg.evaluate("document.querySelector('#p-akce').classList.contains('on')")
            # vlastní popisek: uložit znovu bez dotazu, i dvakrát (tiché uložení drží název)
            pg.evaluate("upravAkci()")
            pg.wait_for_timeout(900)
            req.clear()
            pg.evaluate("()=>{ulozAkci(true); ulozAkci(true)}")
            pg.wait_for_timeout(900)
            assert not pg.evaluate("document.querySelector('#ovl').classList.contains('on')")
            assert len([r for r in req if r[0] == "akce" and r[1]]) == 1, req
            pg.fill("#aNazev", "Nový název")
            pg.evaluate("ulozAkci(true)")
            pg.wait_for_timeout(800)
            pg.evaluate("ulozAkci(true)")            # podruhé už je to „vlastní“ popisek – žádný dotaz
            pg.wait_for_timeout(800)
            assert not pg.evaluate("document.querySelector('#ovl').classList.contains('on')")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_rozepsany_novy_popisek_prezije_odskok_jinam():
    _zaklad()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.evaluate("novaAkce()")
            pg.wait_for_timeout(1000)
            pg.wait_for_timeout(1600)                 # ochrana konceptu po otevření
            pg.click("#aNazev")
            pg.keyboard.type("Moje rozepsaná akce")
            pg.click("nav a[data-p='db']")            # hned (dřív, než doběhne odložené uložení konceptu)
            pg.wait_for_timeout(700)
            pg.click("nav a[data-p='akce']")
            pg.wait_for_timeout(1200)
            assert pg.evaluate("document.querySelector('#aNazev').value") == "Moje rozepsaná akce"
            k = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{port}/api/koncept", headers=hlavicky_aplikace(False))).read())["koncept"]
            assert k and k["zaklad"] == "" and k["data"]["nazev"] == "Moje rozepsaná akce"
            # tlačítko „Upravit“ u vybraného popisku dál otevře vybraný popisek
            pg.click("nav a[data-p='popsat']")
            pg.wait_for_timeout(500)
            pg.click("#psK1 button[onclick='upravAkci()']")
            pg.wait_for_timeout(1200)
            assert pg.evaluate("document.querySelector('#aNazev').value") == pg.evaluate("document.querySelector('#selAkce').value")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ Soupiska ze zápisu
def test_zapis_dvojklik_nahrat_jeden_import(monkeypatch):
    from popisky import zapis as ZA
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    monkeypatch.setattr(ZA, "extrahuj_slova", lambda c: ([], "test"))
    monkeypatch.setattr(ZA, "navrh", lambda s: {"tymy": [{"tym": "A", "nazev": "FC Baník Ostrava", "predpona": "o", "pripona": "z Ostravy",
                                                          "lide": [{"cislo": "16", "jmeno": "Jan Laštůvka", "post": "", "kod": "o16", "zahrnout": True}]}],
                                                "info": {}})
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.click("nav a[data-p='zapis']")
            pg.wait_for_timeout(400)
            pg.set_input_files("#zpSoubor", str(DATA / "two_people.jpg"))
            _cekej(pg, "document.querySelector('#zpLista').style.display!=='none'", 15)
            req.clear()
            pg.evaluate("()=>{const b=document.querySelector('button[onclick=\"zpUloz(true)\"]'); b.click(); b.click()}")
            pg.wait_for_timeout(2500)
            assert len([r for r in req if r[0] == "zapis/uloz"]) == 1, req
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_kontrola_vsechny_fotka_v_poradku_jde_na_dalsi_v_seznamu():
    """Zobrazení Všechny: „Fotka je v pořádku“ u druhé fotky otevře třetí (dřív potvrzená fotka odskočila na konec
    seznamu serveru a program hlásil „Žádná další fotka“, i když zbývaly)."""
    from popisky.zpracovani import Popisovac
    _zaklad()
    a = N.nacti_akci(N.AKCE / "Zápas.txt")
    for f in ("hokej_lavicka.jpg", "obama.jpg", "biden.jpg", "two_people.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        for f in ("hokej_lavicka.jpg", "obama.jpg", "biden.jpg", "two_people.jpg"):
            p.zpracuj(N.VSTUP / f, znovu=True)
    finally:
        p.zavri()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(900)
            pg.click("#kFiltr a[data-f=vse]")
            pg.wait_for_timeout(700)
            poradi = pg.evaluate("[...document.querySelectorAll('#kFotky .it')].map(d=>d.dataset.id)")
            kon = pg.evaluate("KSEZ.filter(f=>f.kontrola).length")
            assert len(poradi) == 4 and kon >= 3, (poradi, kon)
            pg.locator("#kFotky .it").nth(1).click()
            _cekej(pg, f"KDET&&KDET.id==={json.dumps(poradi[1])}", 10)
            pg.wait_for_timeout(500)
            pg.click("#kHotovoBtn")
            _cekej(pg, f"KDET&&KDET.id!=={json.dumps(poradi[1])}||document.querySelector('#kDetail').style.display==='none'", 10)
            pg.wait_for_timeout(300)
            assert pg.evaluate("document.querySelector('#kDetail').style.display") != "none", "návrat do seznamu, i když fotky zbývají"
            assert pg.evaluate("KDET.id") == poradi[2]
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_texty_s_poctem_bez_chybneho_sklonovani():
    """„Načteno 4 fotek“, „1 hráčů v soupisce“, „2 lidí nemá fotku“ – počet je teď za dvojtečkou (správně pro každé číslo)."""
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            for jazyk in ("cs", "sk", "en"):
                pg.evaluate(f"()=>{{LANG='{jazyk}'}}")
                for k, v in (("toast_nacteno", {"n": 4}), ("dk_nacteno", {"c": 2, "n": 1}), ("toast_hotovo", {"n": 3}),
                             ("dk_titul", {"n": 2}), ("kl_hracu", {"n": 1}), ("kl_hracu_bez_fotek", {"n": 1}),
                             ("db_pozor", {"n": 2}), ("db_pozor_sk", {"n": 2, "s": "Hokej"})):
                    txt = pg.evaluate("([k,v])=>t_raw(k,v)", [k, v])
                    for spatne in ("4 fotek", "2 fotek", "3 fotek", "2 fotiek", "4 fotiek", "1 hráčů", "1 hráčov", "2 lidí", "2 ľudí",
                                   "1 players", "4 photos loaded", "2 people have"):
                        assert spatne not in txt, (jazyk, k, txt)
            pg.evaluate("()=>{LANG='cs'}")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_karta_klubu_vyber_sportu_neni_useknuty():
    """Databáze → Kluby a týmy při šířce 1280: „Hokej – odhad“ / „— sport nezadán —“ ve výběru sportu bylo useknuté."""
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    S.vytvor_klub("HC Oceláři Třinec")
    S.uloz_osobu(None, {"jmeno": "Petr Dvořák", "skupina": "Hokej", "klub": "HC Oceláři Třinec", "cislo": "9"})
    S.vytvor_klub("HC Dukla Jihlava Mládež Extraliga Juniorů U20")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            for jazyk in ("cs", "hu"):
                pg, ch, _ = _stranka(b, port)
                pg.evaluate(f"document.querySelector('#lang a[data-l={jazyk}]').click()")
                pg.wait_for_timeout(400)
                pg.evaluate("ukaz('db')")
                pg.wait_for_timeout(800)
                pg.evaluate("prepniTab('kluby')")
                pg.wait_for_timeout(600)
                chybi = pg.evaluate("""()=>{const c=document.createElement('canvas').getContext('2d'); const out=[];
                  document.querySelectorAll('#tab-kluby .kl-h select.sp').forEach(s=>{const cs=getComputedStyle(s); c.font=cs.fontSize+' '+cs.fontFamily;
                    const txt=s.options[s.selectedIndex].text, w=c.measureText(txt).width+parseFloat(cs.paddingLeft)+parseFloat(cs.paddingRight);
                    const k=s.closest('.kl').getBoundingClientRect(), r=s.getBoundingClientRect();
                    if(w>s.clientWidth+1||r.right>k.right)out.push(txt+' '+Math.round(w)+'>'+s.clientWidth)}); return out}""")
                assert not chybi, (jazyk, chybi)
                assert not ch, ch
                pg.close()
            pg, ch, _ = _stranka(b, port)
            pg.evaluate("document.querySelector('#lang a[data-l=cs]').click()")
            pg.wait_for_timeout(300)
            b.close()
    finally:
        srv.shutdown()


def test_znovu_rozpoznat_dvojklik_jeden_pozadavek():
    _zaklad()
    _nacteno()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(800)
            pg.select_option("#kAkce", "Politika")
            pg.wait_for_timeout(600)
            req.clear()
            pg.evaluate("()=>{const b=document.querySelector('#btnKPrepocitat'); b.click(); b.click()}")
            pg.wait_for_timeout(1500)
            assert len([r for r in req if r[0] == "kontrola/prepocitat"]) == 1, req
            _cekej(pg, "!document.querySelector('#btnKPrepocitat').disabled", 10)
            assert not ch, ch
            b.close()
    finally:
        for _ in range(300):
            from popisky import kontrola as K
            if not K.PREPOCET["bezi"]:
                break
            time.sleep(0.1)
        srv.shutdown()


def test_uceni_nevim_dvojklik_skryje_jen_jednu_skupinu():
    """Učení → „Kdo je to?“ → „Nevím“: dvojklik dřív poslal dva požadavky a ze seznamu zmizela i další skupina."""
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, req = _stranka(b, port)
            pg.evaluate("ukaz('uceni')")
            pg.wait_for_timeout(800)
            pg.evaluate("""()=>{const a={clenove:['x1']}, b={clenove:['x2']}; UC=UC||{}; UC.nezname=[a,b]; window.__b=b; kresliUceni=()=>{};
              const puv=window.fetch.bind(window); window.fetch=(u,o)=>String(u).startsWith('/api/uceni/skryt')
                ?new Promise(r=>setTimeout(()=>r(new Response('{"ok":true}',{status:200,headers:{'Content-Type':'application/json'}})),300)):puv(u,o);
              const t=document.createElement('button'); t.id='tNevim'; t.setAttribute('onclick','uceniSkryj(0)'); document.querySelector('#p-uceni').appendChild(t)}""")
            req.clear()
            pg.evaluate("()=>{const t=document.querySelector('#tNevim'); t.click(); t.click()}")
            pg.wait_for_timeout(900)
            assert pg.evaluate("UC.nezname.length===1&&UC.nezname[0]===window.__b")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_kontrola_skryta_zalozka_publikum_neni_aktivni():
    _zaklad()
    _nacteno()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(800)
            pg.evaluate("()=>{KFILTR='pub'; nactiKontrolu()}")      # např. po odebrání posledních fotek publika
            pg.wait_for_timeout(700)
            aktivni = pg.evaluate("[...document.querySelectorAll('#kFiltr a.on')].filter(a=>a.offsetParent).map(a=>a.dataset.f)")
            assert len(aktivni) == 1, aktivni
            assert pg.evaluate("document.querySelectorAll('#kFotky .it').length") >= 1
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_otevrit_chybejici_slozku_rekne_proc():
    """„Otevřít ve Finderu“ / „Otevřít hotové“ u složky na odpojeném disku dřív neudělalo nic a nic neřeklo."""
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.evaluate("()=>{VSTUP='/Volumes/Odpojeny disk/Fotky'; document.querySelector('#naMiste').checked=true; otevriHotovo()}")
            pg.wait_for_timeout(700)
            assert "neexistuje" in pg.evaluate("document.querySelector('#toast').innerText"), pg.evaluate("document.querySelector('#toast').innerText")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()


def test_prazdna_slozka_a_zastaveni_srozumitelne():
    """Prázdná složka dřív hlásila „Načteno 0 fotek“, zastavený běh „Hotovo – N fotek“."""
    _zaklad()
    prazdna = N.KOREN / "prazdna_slozka"
    prazdna.mkdir(exist_ok=True)
    for f in ("obama.jpg", "biden.jpg", "two_people.jpg", "hokej_lavicka.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.evaluate("()=>{const s=document.querySelector('#selAkce'); s.value='Politika'; s.onchange()}")
            pg.evaluate(f"()=>{{VSTUP={json.dumps(str(prazdna))}}}")
            pg.click("#btnNacist")
            pg.wait_for_timeout(500)
            _cekej(pg, "!BEZI", 60)
            pg.wait_for_timeout(200)
            assert "nejsou žádné fotky" in pg.inner_text("#toast"), pg.inner_text("#toast")
            assert "nejsou žádné fotky" in pg.evaluate("document.querySelector('#log').textContent")
            pg.evaluate(f"()=>{{VSTUP={json.dumps(str(N.VSTUP))}}}")
            pg.evaluate("document.querySelector('#znovu').checked=true")
            pg.click("#btnStart")
            _cekej(pg, "document.querySelector('#btnStop').style.display===''", 10)
            pg.click("#btnStop")
            _cekej(pg, "!BEZI", 120)
            pg.wait_for_timeout(200)
            assert "Zastaveno" in pg.inner_text("#toast"), pg.inner_text("#toast")
            assert not ch, ch
            b.close()
    finally:
        shutil.rmtree(prazdna, ignore_errors=True)
        srv.shutdown()


def test_dalsi_kroky_zkontrolovat_otevre_spravny_popisek():
    """Kontrola měla z minula vybraný jiný popisek / zobrazení – „Zkontrolovat (N)“ pak ukázal cizí nebo žádné fotky."""
    from popisky.zpracovani import Popisovac
    _zaklad()
    a = N.nacti_akci(N.AKCE / "Zápas.txt")
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "two_people.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "two_people.jpg", znovu=True)
    finally:
        p.zavri()
    nova = N.KOREN / "nove_fotky"
    nova.mkdir(exist_ok=True)
    shutil.copy(DATA / "hokej_lavicka.jpg", nova / "lavicka.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(800)
            pg.select_option("#kAkce", "Zápas")
            pg.wait_for_timeout(500)
            pg.click("#kFiltr a[data-f=ok]")
            pg.wait_for_timeout(500)
            pg.click("nav a[data-p='popsat']")
            pg.wait_for_timeout(500)
            pg.evaluate(f"()=>{{const s=document.querySelector('#selAkce'); s.value='Politika'; s.onchange(); VSTUP={json.dumps(str(nova))}}}")
            pg.click("#btnNacist")
            pg.wait_for_timeout(500)
            _cekej(pg, "!BEZI&&document.querySelector('#dkKontrola').style.display!=='none'", 90)
            pg.click("#dkKontrola")
            pg.wait_for_timeout(1000)
            assert pg.evaluate("document.querySelector('#kAkce').value") == "Politika"
            assert pg.evaluate("KFILTR") == "kon"
            assert pg.evaluate("[...document.querySelectorAll('#kFotky .fn')].map(e=>e.textContent)") == ["lavicka.jpg"]
            assert not ch, ch
            b.close()
    finally:
        shutil.rmtree(nova, ignore_errors=True)
        srv.shutdown()


def test_karta_v_popsat_otevre_kontrolu_se_svym_popiskem():
    from popisky.zpracovani import Popisovac
    _zaklad()
    a = N.nacti_akci(N.AKCE / "Zápas.txt")
    for f in ("two_people.jpg", "obama.jpg"):
        shutil.copy(DATA / f, N.VSTUP / f)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        for f in ("two_people.jpg", "obama.jpg"):
            p.zpracuj(N.VSTUP / f, znovu=True)
    finally:
        p.zavri()
    nova = N.KOREN / "nove_fotky"
    nova.mkdir(exist_ok=True)
    shutil.copy(DATA / "hokej_lavicka.jpg", nova / "lavicka.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.click("nav a[data-p='kontrola']")
            pg.wait_for_timeout(800)
            pg.select_option("#kAkce", "Zápas")
            pg.wait_for_timeout(500)
            pg.click("nav a[data-p='popsat']")
            pg.wait_for_timeout(500)
            pg.evaluate(f"()=>{{const s=document.querySelector('#selAkce'); s.value='Politika'; s.onchange(); VSTUP={json.dumps(str(nova))}}}")
            pg.click("#btnNacist")
            pg.wait_for_timeout(500)
            _cekej(pg, "!BEZI&&document.querySelectorAll('#res .it').length===1", 90)
            pg.click("#res .it")
            _cekej(pg, "KDET&&document.querySelector('#kDetail').style.display!=='none'", 10)
            pg.wait_for_timeout(1000)
            assert pg.evaluate("document.querySelector('#kAkce').value") == "Politika"
            assert "1 z 1" in pg.inner_text("#kZbyvaText"), pg.inner_text("#kZbyvaText")
            assert not ch, ch
            b.close()
    finally:
        shutil.rmtree(nova, ignore_errors=True)
        srv.shutdown()


def test_oznameni_spravce_neprepise_otevrene_okno(monkeypatch):
    """Okno „Jsi správce“ (kontrola role každou minutu) dřív přepsalo právě otevřené okno – rozepsaná práce pryč."""
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    N.nastav_hodnotu("SPRAVCE_OZNAMENO", "ano")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _webkit(pw)
            pg, ch, _ = _stranka(b, port)
            pg.evaluate("()=>{zeptej('Rozepsané okno','text uživatele')}")
            pg.wait_for_timeout(300)
            N.nastav_hodnotu("SPRAVCE_OZNAMENO", "")
            monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
            pg.evaluate("()=>{hlidejRoli()}")
            pg.wait_for_timeout(800)
            assert pg.evaluate("!!document.querySelector('#dlgIn')") and pg.evaluate("document.querySelector('#dlgIn').value") == "text uživatele"
            assert str(N.nacti_nastaveni().get("SPRAVCE_OZNAMENO", "")) != "ano"     # oznámí se, až bude okno zavřené
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(200)
            pg.evaluate("()=>{hlidejRoli()}")
            pg.wait_for_timeout(800)
            assert pg.evaluate("document.querySelector('#ovl').classList.contains('on')")
            assert not ch, ch
            b.close()
    finally:
        srv.shutdown()
