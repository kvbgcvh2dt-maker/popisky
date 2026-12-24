"""Audit 4 H: plynulost obrazovky Popsat fotky (dolní část: průběh, statistiky, karty výsledků).

Měřitelné vlastnosti místo časů (časy na sdíleném stroji kolísají):
- návrat na Popsat fotky nepřestaví stejné karty (dřív 1500 karet znovu při každém přepnutí / gestu zpět),
- změněný výsledek se vymění na místě, ostatní karty zůstanou,
- mnoho výsledků najednou = jedno vložení do stránky (ne stovky),
- dotaz na průběh nikdy dvakrát souběžně a řádky logu se nezdvojí, i když server odpovídá pomalu,
- tik průběhu bez změny na stránce nic nepřepisuje.
"""
import threading

import pytest
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from conftest import N, DATA, akce
from popisky import server

POCET = 400


def _vysledky(n=POCET):
    src = Image.open(DATA / "two_people.jpg").convert("RGB")
    src.thumbnail((320, 320))
    out = []
    for i in range(n):
        p = N.VSTUP / f"DSC_{i:05d}.jpg"
        src.save(p, quality=60)
        pc = str(p.resolve())
        server.POVOLENE_NAHLEDY.add(pc)
        out.append({"soubor": p.name, "cesta": pc, "akce": "Zápas", "jmena": ["Jan Novák"], "zdroje": ["tvář"],
                    "kody": ["o16"], "cisla": ["16"], "typy": ["tvar"], "kontrola": ["Neznámá tvář"] if i % 5 == 0 else [],
                    "popisek": f"Utkání. Na snímku Jan Novák ({i}).", "nacteno": True})
    return out


def _stranka(pw, port, prohlizec="chromium"):
    try:
        b = getattr(pw, prohlizec).launch()
    except Exception:
        pytest.skip(f"{prohlizec} pro Playwright není nainstalovaný")
    pg = b.new_page(viewport={"width": 1500, "height": 950})
    chyby = []
    pg.on("pageerror", lambda e: chyby.append(str(e)))
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_timeout(1200)
    return b, pg, chyby


def _priprav():
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    akce("Zápas", popisek="Utkání. [[Na snímku %JMENA%.]]")
    server.ULOHA.reset()
    server.ULOHA.typ = "popis"


SLEDUJ_RES = """()=>{window.__mut=0; window.__mo&&window.__mo.disconnect();
  window.__mo=new MutationObserver(m=>{m.forEach(x=>{if(x.type==='childList')window.__mut+=1})});
  window.__mo.observe(document.querySelector('#res'),{childList:true})}"""


def _cekej(pg, vyraz, limit=20.0):
    """wait_for_function nejde (CSP stránky zakazuje eval) – čeká se dotazováním."""
    konec = time.time() + limit
    while time.time() < konec:
        if pg.evaluate(f"()=>!!({vyraz})"):
            return
        pg.wait_for_timeout(50)
    raise AssertionError("nedočkal jsem se: " + vyraz)


def _cekej_karty(pg, n):
    _cekej(pg, f"document.querySelectorAll('#res .it').length==={n}")


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])      # webkit = engine okna aplikace na Macu
def test_navrat_na_popsat_neprestavi_stejne_karty(prohlizec):
    _priprav()
    vys = _vysledky()
    server.ULOHA.vysledky = list(vys)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port, prohlizec)
            pg.evaluate("ukaz('popsat')")
            _cekej_karty(pg, POCET)
            assert pg.evaluate("$('#sOk').textContent") == str(POCET - POCET // 5)
            assert pg.evaluate("$('#sKon').textContent") == str(POCET // 5)
            # označ všechny karty – po návratu musí být tytéž prvky (nic se nepostavilo znovu)
            pg.evaluate("document.querySelectorAll('#res .it').forEach(d=>d.__h=1)")
            pg.evaluate(SLEDUJ_RES)
            for _ in range(5):                                  # přepínání stránek / gesto zpět a vpřed
                pg.evaluate("ukaz('kontrola'); ukaz('popsat')")
                pg.wait_for_timeout(150)
            pg.wait_for_timeout(600)
            assert pg.evaluate("window.__mut") == 0, "stejné karty se nesmí stavět znovu"
            assert pg.evaluate("[...document.querySelectorAll('#res .it')].every(d=>d.__h===1)")
            assert pg.evaluate("$('#sOk').textContent") == str(POCET - POCET // 5)

            # jedna fotka se změnila (např. opravená v Kontrole) -> vymění se jen její karta
            with server.ULOHA.zamek:
                server.ULOHA.vysledky[11] = dict(server.ULOHA.vysledky[11], jmena=["Petr Svoboda"], kontrola=["x"])
            pg.evaluate(SLEDUJ_RES)
            pg.evaluate("ukaz('kontrola'); ukaz('popsat')")
            _cekej(pg, "[...document.querySelectorAll('#res .it .fn')].some(e=>e.textContent==='DSC_00011.jpg'&&e.closest('.it').textContent.includes('Petr Svoboda'))")
            pg.wait_for_timeout(300)
            assert pg.evaluate("window.__mut") <= 2                      # replaceWith = jedno odebrání + jedno vložení
            assert pg.evaluate("[...document.querySelectorAll('#res .it')].filter(d=>d.__h!==1).length") == 1
            assert pg.evaluate("$('#sKon').textContent") == str(POCET // 5 + 1)
            # pořadí zůstává (nejnovější nahoře)
            assert pg.evaluate("document.querySelector('#res .it .fn').textContent") == f"DSC_{POCET - 1:05d}.jpg"

            # fotka zmizela z disku -> karta zmizí, počty sedí
            (N.VSTUP / "DSC_00003.jpg").unlink()
            pg.evaluate("ukaz('kontrola'); ukaz('popsat')")
            _cekej_karty(pg, POCET - 1)
            assert pg.evaluate("$('#sOk').textContent") == str(POCET - POCET // 5 - 2)
            # jiný jazyk -> karty se přeloží (podpis karty obsahuje jazyk)
            pg.evaluate("LANG='en'; ukaz('kontrola'); ukaz('popsat')")
            pg.wait_for_timeout(800)
            assert pg.evaluate("[...document.querySelectorAll('#res .it')].every(d=>d.__h!==1)")
            assert not chyby, chyby
            b.close()
    finally:
        server.ULOHA.reset()
        srv.shutdown()


def test_mnoho_vysledku_najednou_jedno_vlozeni():
    """Okno otevřené během běhu (nebo po dlouhé pauze) dostane stovky výsledků v jednom tiku."""
    _priprav()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            vys = _vysledky()
            with server.ULOHA.zamek:
                server.ULOHA.vysledky = list(vys)
                server.ULOHA.bezi = True
                server.ULOHA.celkem = POCET
                server.ULOHA.hotovo = POCET
            pg.evaluate(SLEDUJ_RES)
            pg.evaluate("odLog=0; odVys=0; bezi(true); sleduj()")
            _cekej_karty(pg, POCET)
            pg.wait_for_timeout(800)
            assert pg.evaluate("window.__mut") <= 2, pg.evaluate("window.__mut")   # dřív 400 vložení
            assert pg.evaluate("$('#sOk').textContent") == str(POCET - POCET // 5)
            # náhledy se dál načítají líně – jen ty u obrazovky
            assert pg.evaluate("[...document.querySelectorAll('#res .it .img')].filter(e=>e.style.backgroundImage).length") < 60
            with server.ULOHA.zamek:
                server.ULOHA.bezi = False
            pg.wait_for_timeout(1000)
            assert not chyby, chyby
            b.close()
    finally:
        server.ULOHA.reset()
        srv.shutdown()


def test_prubeh_bez_soubeznych_dotazu_a_bez_zdvojeneho_logu(monkeypatch):
    """Server zaneprázdněný popisováním odpovídá pomalu: tiky se dřív nakupily (3–4 dotazy naráz)
    a stejné řádky logu se vypsaly víckrát."""
    _priprav()
    puvodni = server.ULOHA.stav

    def pomaly(*a, **k):
        time.sleep(1.6)
        return puvodni(*a, **k)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            beh = {"ted": 0, "max": 0}
            zamek = threading.Lock()

            def zacatek(r):
                if "/api/prubeh" in r.url:
                    with zamek:
                        beh["ted"] += 1
                        beh["max"] = max(beh["max"], beh["ted"])

            def konec(r):
                if "/api/prubeh" in r.url:
                    with zamek:
                        beh["ted"] -= 1
            pg.on("request", zacatek)
            pg.on("requestfinished", konec)
            pg.on("requestfailed", konec)
            monkeypatch.setattr(server.ULOHA, "stav", pomaly)
            with server.ULOHA.zamek:
                server.ULOHA.bezi = True
                server.ULOHA.log = [{"t": "12:00:00", "text": f"řádek {i}"} for i in range(5)]
            pg.evaluate("odLog=0; odVys=0; $('#log').textContent=''; bezi(true); sleduj()")
            pg.wait_for_timeout(6000)
            assert beh["max"] == 1, beh
            text = pg.evaluate("$('#log').textContent")
            for i in range(5):
                assert text.count(f"řádek {i}\n") == 1, text
            with server.ULOHA.zamek:
                server.ULOHA.bezi = False
            pg.wait_for_timeout(2500)
            assert pg.evaluate("BEZI") is False                  # konec běhu se pozná i s pomalým serverem
            assert not chyby, chyby
            b.close()
    finally:
        server.ULOHA.reset()
        srv.shutdown()


def test_tik_bez_zmeny_nic_neprepisuje():
    _priprav()
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            with server.ULOHA.zamek:
                server.ULOHA.bezi = True
                server.ULOHA.celkem = 10
                server.ULOHA.hotovo = 4
            pg.evaluate("odLog=0; odVys=0; bezi(true); sleduj()")
            pg.wait_for_timeout(1600)
            pg.evaluate("""()=>{window.__m=0; const mo=new MutationObserver(m=>window.__m+=m.length);
              ['#sHot','#sOk','#sKon','#bar','#res','#log'].forEach(s=>mo.observe(document.querySelector(s),{subtree:true,childList:true,attributes:true,characterData:true}))}""")
            pg.wait_for_timeout(3000)                            # ~4 tiky bez nové fotky
            assert pg.evaluate("window.__m") == 0
            assert pg.evaluate("$('#sHot').textContent") == "4" and pg.evaluate("$('#bar').style.width") == "40%"
            with server.ULOHA.zamek:
                server.ULOHA.hotovo = 5
            pg.wait_for_timeout(1200)
            assert pg.evaluate("$('#sHot').textContent") == "5" and pg.evaluate("$('#bar').style.width") == "50%"
            with server.ULOHA.zamek:
                server.ULOHA.bezi = False
            pg.wait_for_timeout(1000)
            assert not chyby, chyby
            b.close()
    finally:
        server.ULOHA.reset()
        srv.shutdown()
