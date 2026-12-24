"""Audit 5 V: mřížka výsledků Popsat fotky (#res) při stovkách karet.

Rozhodnutí (viz REPORT.md): žádná plná virtualizace – zůstává content-visibility:auto, k tomu
- počty a „Další kroky“ z dat (RES_KARTY), ne z prvků v DOM,
- víc výsledků najednou = jedno parsování HTML a jedno vložení,
- nové karty nahoře během běhu neposunou, kam se uživatel dívá (nejvýš o jeden řádek – přeskládání mřížky),
- odhad výšky nevykreslené karty (contain-intrinsic-size) = změřená výška karet, přepočet při změně šířky.
"""
import time

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

from conftest import N, DATA, akce
from popisky import server

POCET = 500          # reálně se popisuje nejvýš ~500 fotek najednou


def _vysledky(n=POCET, predpona="DSC"):
    src = Image.open(DATA / "two_people.jpg").convert("RGB")
    src.thumbnail((320, 320))
    out = []
    for i in range(n):
        p = N.VSTUP / f"{predpona}_{i:05d}.jpg"
        src.save(p, quality=60)
        pc = str(p.resolve())
        server.POVOLENE_NAHLEDY.add(pc)
        out.append({"soubor": p.name, "cesta": pc, "akce": "Zápas", "id": f"id{i}", "jmena": ["Jan Novák"], "zdroje": ["tvář"],
                    "kody": ["o16"], "cisla": ["16"], "typy": ["tvar"], "kontrola": ["Neznámá tvář"] if i % 5 == 0 else [],
                    "popisek": f"Utkání. Na snímku Jan Novák ({i}).", "nacteno": True})
    return out


def _cekej(pg, vyraz, limit=20.0):
    konec = time.time() + limit
    while time.time() < konec:
        if pg.evaluate(f"()=>!!({vyraz})"):
            return
        pg.wait_for_timeout(50)
    raise AssertionError("nedočkal jsem se: " + vyraz)


def _spust(prohlizec, vys, sirka=1500):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    akce("Zápas", popisek="Utkání. [[Na snímku %JMENA%.]]")
    server.ULOHA.reset()
    server.ULOHA.typ = "popis"
    server.ULOHA.vysledky = list(vys)
    srv, port = server.spust_server(0)
    pw = sync_playwright().start()
    try:
        b = getattr(pw, prohlizec).launch()
    except Exception:
        pw.stop(); srv.shutdown()
        pytest.skip(f"{prohlizec} pro Playwright není nainstalovaný")
    pg = b.new_page(viewport={"width": sirka, "height": 950})
    chyby = []
    pg.on("pageerror", lambda e: chyby.append(str(e)))
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_timeout(1000)
    pg.evaluate("ukaz('popsat')")
    if vys:
        _cekej(pg, f"RES_KARTY.size==={len(vys)}")
    pg.wait_for_timeout(300)

    def konec():
        b.close(); pw.stop(); server.ULOHA.reset(); srv.shutdown()
    return pg, chyby, konec


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_pocty_a_dalsi_kroky_z_dat(prohlizec):
    vys = _vysledky()
    vys[7] = dict(vys[7], chyba="Soubor nejde přečíst", jmena=[])
    pg, chyby, konec = _spust(prohlizec, vys)
    try:
        kon = sum(1 for i in range(POCET) if i % 5 == 0 or i == 7)
        assert pg.evaluate("$('#sKon').textContent") == str(kon)
        assert pg.evaluate("$('#sOk').textContent") == str(POCET - kon)
        assert pg.evaluate("resPocty()") == {"kon": kon, "ok": POCET - kon, "nac": POCET, "chyb": 1}
        assert pg.is_visible("#dalsiKroky") and pg.is_visible("#dkDiag")
        assert str(kon) in pg.inner_text("#dkTitul") and str(POCET) in pg.inner_text("#dkTitul")
        # počty nezávisí na tom, co je zrovna v DOM (karty mimo obrazovku, budoucí virtualizace)
        pg.evaluate("()=>{const r=$('#res'); window.__k=[...r.children]; r.textContent=''; dalsiKroky()}")
        assert str(kon) in pg.inner_text("#dkTitul") and pg.is_visible("#dkDiag")
        pg.evaluate("()=>{$('#res').append(...window.__k)}")
        # výsledek bez klíče (bez cesty, id i souboru) se dřív do „Dalších kroků“ nepočítal
        pg.evaluate("()=>{pridejVysledek({jmena:[],kontrola:['x'],nacteno:true}); dalsiKroky()}")
        assert pg.evaluate("resPocty().kon") == kon + 1
        # zrušení načtení / nový běh vyprázdní data i mřížku
        pg.evaluate("resVyprazdni(); dalsiKroky()")
        assert pg.evaluate("[RES_KARTY.size, $('#res').children.length, ok, kon]") == [0, 0, 0, 0]
        assert not pg.is_visible("#dalsiKroky")
        assert not chyby, chyby
    finally:
        konec()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_davka_jedno_vlozeni_stejne_karty_a_klik(prohlizec):
    pg, chyby, konec = _spust(prohlizec, [])
    try:
        vys = _vysledky()
        pg.evaluate("""()=>{window.__mut=0; new MutationObserver(m=>m.forEach(x=>{if(x.type==='childList')window.__mut++}))
            .observe(document.querySelector('#res'),{childList:true})}""")
        pg.evaluate("a=>pridejVysledky(a)", vys)
        pg.wait_for_timeout(300)
        assert pg.evaluate("window.__mut") == 1
        assert pg.evaluate("$('#res').children.length") == POCET
        assert pg.evaluate("document.querySelector('#res .it .fn').textContent") == f"DSC_{POCET - 1:05d}.jpg"   # nejnovější nahoře
        # karta z dávky má stejnou podobu jako karta přidaná samostatně
        stejna = pg.evaluate("""()=>{const v=%s; const a=document.querySelector('#res .it:last-child'); const b=kartaVysledku(v);
            return a.outerHTML===b.outerHTML}""" % __import__("json").dumps(vys[0], ensure_ascii=False))
        assert stejna
        karta = pg.evaluate("""()=>{const d=document.querySelector('#res .it:last-child');
            return [!!d.querySelector('.img[data-bg*="/api/nahled?cesta="]'), d.querySelector('.b.w')?.textContent, !!d.querySelector('.b.nac'),
                    d.querySelector('.nm .tag').textContent, !!d.querySelector('.pr'), d.querySelector('.cap').textContent, d.style.cursor]}""")
        assert karta[0] and karta[1] and karta[2] and "Jan Novák" in karta[3] and karta[4] and "Jan Novák (0)" in karta[5]
        assert karta[6] == "pointer"
        # opakovaný výsledek = pořád jedna karta, počty sedí
        pg.evaluate("a=>pridejVysledky(a)", [dict(vys[3], kontrola=["x"]), dict(vys[4])])
        assert pg.evaluate("[RES_KARTY.size, $('#res').children.length]") == [POCET, POCET]
        assert pg.evaluate("ok+kon") == POCET
        # náhledy jen u obrazovky
        pg.wait_for_timeout(500)
        assert pg.evaluate("[...document.querySelectorAll('#res .it .img')].filter(e=>e.style.backgroundImage).length") < 80
        # klik na kartu otevře fotku v Kontrole
        pg.evaluate("window.kOtevri=id=>{window.__otevreno=id}")
        pg.evaluate("document.querySelector('#res .it:last-child').click()")
        assert pg.evaluate("window.__otevreno") == "id0"
        assert pg.evaluate("document.querySelector('#p-kontrola').classList.contains('on')")
        assert not chyby, chyby
    finally:
        konec()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_nove_karty_neposunou_pohled(prohlizec):
    vys = _vysledky(200)
    pg, chyby, konec = _spust(prohlizec, vys, sirka=1600)
    try:
        pg.evaluate("()=>{const m=document.querySelector('main'); m.scrollTop=m.scrollHeight/2}")
        pg.wait_for_timeout(400)
        ref = pg.evaluate("""()=>{const m=document.querySelector('main'), mt=m.getBoundingClientRect().top;
            const e=[...document.querySelectorAll('#res .it')].find(d=>d.getBoundingClientRect().top>mt+60); return e.querySelector('.fn').textContent}""")
        vyska = pg.evaluate("Math.round(document.querySelector('#res .it').getBoundingClientRect().height)+12")
        poz = "fn=>{const e=[...document.querySelectorAll('#res .it')].find(d=>d.querySelector('.fn').textContent===fn); return e.getBoundingClientRect().top}"
        a = pg.evaluate(poz, ref)
        for t in range(10):                                         # 10 tiků po 3 fotkách (jako při popisování)
            pg.evaluate("a=>pridejVysledky(a)", [dict(vys[0], soubor=f"T{t}_{j}.jpg", cesta=f"/t{t}_{j}") for j in range(3)])
            pg.wait_for_timeout(120)
            b = pg.evaluate(poz, ref)
            assert abs(b - a) <= vyska + 4, (t, a, b, vyska)        # nejvýš o řádek (karty se v mřížce přeskládají)
        pg.evaluate("a=>pridejVysledek(a)", dict(vys[0], soubor="J.jpg", cesta="/j"))        # i po jedné
        assert abs(pg.evaluate(poz, ref) - a) <= vyska + 4
        # na začátku seznamu se nové karty objeví nahoře a pohled zůstane nahoře
        pg.evaluate("document.querySelector('main').scrollTop=0")
        pg.wait_for_timeout(150)
        pg.evaluate("a=>pridejVysledky(a)", [dict(vys[0], soubor=f"Z{j}.jpg", cesta=f"/z{j}") for j in range(4)])
        assert pg.evaluate("document.querySelector('main').scrollTop") == 0
        assert pg.evaluate("document.querySelector('#res .it .fn').textContent") == "Z3.jpg"
        assert not chyby, chyby
    finally:
        konec()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_odhad_vysky_a_responzivni_sloupce(prohlizec):
    pg, chyby, konec = _spust(prohlizec, _vysledky(), sirka=1600)
    try:
        pg.wait_for_timeout(400)
        # řádky mají různou výšku (karta s problémy je vyšší) – odhad musí ležet mezi nejnižší a nejvyšší kartou v okně
        VYSKY = """()=>{const mr=document.querySelector('main').getBoundingClientRect();
            return [...document.querySelectorAll('#res .it')].map(d=>d.getBoundingClientRect()).filter(r=>r.bottom>mr.top&&r.top<mr.bottom).map(r=>r.height)}"""
        h = pg.evaluate(VYSKY)
        odhad = pg.evaluate("parseFloat($('#res').style.getPropertyValue('--it-h'))")
        assert min(h) - 2 <= odhad <= max(h) + 2 and odhad != 320, (odhad, h)
        assert pg.evaluate("getComputedStyle(document.querySelector('#res .it')).contentVisibility") in ("auto", "")
        sl = "getComputedStyle($('#res')).gridTemplateColumns.split(' ').length"
        siroko = pg.evaluate(sl)
        pg.set_viewport_size({"width": 1000, "height": 900})
        pg.wait_for_timeout(500)
        assert pg.evaluate(sl) < siroko                              # počet sloupců dál podle šířky
        pg.evaluate("()=>{const m=document.querySelector('main'); m.scrollTop=$('#res').offsetTop+400}")   # (úzké okno: mřížka může být pod okrajem)
        pg.wait_for_timeout(500)
        h2 = pg.evaluate(VYSKY)
        odhad2 = pg.evaluate("parseFloat($('#res').style.getPropertyValue('--it-h'))")
        assert min(h2) - 2 <= odhad2 <= max(h2) + 2 and odhad2 != odhad, (odhad2, h2)
        # rolování celým seznamem: posuvník nemění délku víc než o pár procent
        h0 = pg.evaluate("document.querySelector('main').scrollHeight")
        pg.evaluate("""async()=>{const m=document.querySelector('main'); for(let i=0;i<=20;i++){m.scrollTop=(m.scrollHeight-m.clientHeight)*i/20;
            await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))}}""")
        h1 = pg.evaluate("document.querySelector('main').scrollHeight")
        assert abs(h1 - h0) / h0 < 0.05, (h0, h1)
        assert not chyby, chyby
    finally:
        konec()
