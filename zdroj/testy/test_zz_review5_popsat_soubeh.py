"""Review 5: souběh na obrazovce Popsat fotky (sleduj × obnovVysledky × Zrušit načtení) a přehled na serveru.

UI testy podvrhnou fetch v okně (api je const) a řídí, kdy která odpověď přijde.
"""
import json
import threading
import time

import pytest
from playwright.sync_api import sync_playwright

from conftest import N, akce
from popisky import kontrola as K
from popisky import server


MOCK = """()=>{const puv=window.fetch.bind(window); window.__p=[]; window.__srv={vys:[],log:[],bezi:true,hotovo:0,celkem:10};
  window.__vys=[]; window.__auto=false; window.__off=0; const n0=Date.now; Date.now=()=>n0()+window.__off;
  const odp=x=>new Response(JSON.stringify(x),{status:200,headers:{'Content-Type':'application/json'}});
  window.__odp=odp;
  window.fetch=(u,o)=>{u=String(u);
    if(u.startsWith('/api/prubeh')){const q=new URLSearchParams(u.split('?')[1]||''), ol=+q.get('od_log')||0, ov=+q.get('od_vys')||0;
      const s=window.__srv, x={bezi:s.bezi,typ:'popis',hotovo:s.hotovo,celkem:s.celkem,hlida:false,log:s.log.slice(ol),vysledky:s.vys.slice(ov),
        pocet_log:s.log.length,pocet_vys:s.vys.length,nauceno:{tvari:0,osoby:[]}};
      if(window.__auto)return Promise.resolve(odp(x));
      return new Promise(r=>window.__p.push({u,r,x}))}
    if(u.startsWith('/api/vysledky')){const snap=JSON.parse(JSON.stringify(window.__srv.vys)); return new Promise(r=>window.__vys.push({r,snap}))}
    if(u.startsWith('/api/zrusit_nacteni'))return Promise.resolve(odp({ok:true,zahozeno:0}));
    return puv(u,o)}}"""


def _v(i, kon=False):
    return {"soubor": f"F_{i}.jpg", "id": f"id{i}", "akce": "Zápas", "jmena": ["Jan Novák"], "zdroje": ["tvář"],
            "kontrola": ["x"] if kon else [], "popisek": f"Popisek {i}"}


def _cekej(pg, vyraz, limit=10.0):
    konec = time.time() + limit
    while time.time() < konec:
        if pg.evaluate(f"()=>!!({vyraz})"):
            return
        pg.wait_for_timeout(40)
    raise AssertionError("nedočkal jsem se: " + vyraz)


@pytest.fixture
def stranka():
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    akce("Zápas", popisek="Utkání. [[Na snímku %JMENA%.]]")
    server.ULOHA.reset()
    srv, port = server.spust_server(0)
    pw = sync_playwright().start()
    b = pw.chromium.launch()
    pg = b.new_page(viewport={"width": 1400, "height": 900})
    chyby = []
    pg.on("pageerror", lambda e: chyby.append(str(e)))
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_timeout(1000)
    pg.evaluate("ukaz('popsat')")
    pg.wait_for_timeout(300)
    pg.evaluate(MOCK)
    yield pg, chyby
    pg.evaluate("clearInterval(timer)")
    b.close(); pw.stop(); server.ULOHA.reset(); srv.shutdown()


def test_pozdni_odpoved_po_pojistce_se_zahodi(stranka):
    """Po 15 s pojistce jde druhý dotaz; první (starší) odpověď, která dorazí až po něm, nesmí vrátit
    odLog zpět (zdvojený log), ani přepsat počty starším stavem."""
    pg, chyby = stranka
    pg.evaluate("odLog=0; odVys=0; $('#log').textContent=''; bezi(true); sleduj()")
    _cekej(pg, "window.__p.length===1")
    pg.evaluate("window.__off=16000")                       # první dotaz visí déle než pojistka
    _cekej(pg, "window.__p.length===2")
    pg.evaluate("""()=>{const s=window.__srv; s.log=[{t:'1',text:'A'},{t:'2',text:'B'}]; s.hotovo=5;
       const p=window.__p[1]; const x={...p.x,log:s.log.slice(0),hotovo:5,pocet_log:2}; p.r(window.__odp(x))}""")
    _cekej(pg, "$('#log').textContent.includes('B')")
    pg.evaluate("""()=>{const p=window.__p[0]; p.r(window.__odp({...p.x,log:[{t:'1',text:'A'}],hotovo:3,pocet_log:1}))}""")
    pg.wait_for_timeout(300)
    assert pg.evaluate("$('#log').textContent.split('A').length-1") == 1
    assert pg.evaluate("odLog") == 2
    assert pg.evaluate("$('#sHot').textContent") == "5"
    # a průběh běží dál (nezasekl se)
    pg.evaluate("window.__auto=true; window.__srv.hotovo=7; window.__p.forEach(p=>p.r(window.__odp(p.x)))")
    _cekej(pg, "$('#sHot').textContent==='7'")
    assert not chyby, chyby


def test_obnova_v_letu_po_zruseni_nacteni_nevrati_stare_karty(stranka):
    pg, chyby = stranka
    pg.evaluate("window.__srv.vys=[%s]; resVyprazdni(); obnovVysledky(); 0" % ",".join(json.dumps(_v(i)) for i in range(3)))
    _cekej(pg, "window.__vys.length===1")
    pg.evaluate("potvrd=async()=>true")
    pg.evaluate("zrusitNacteni(); 0")
    _cekej(pg, "$('#sOk').textContent==='0'")
    pg.evaluate("window.__vys[0].r(window.__odp({vysledky:window.__vys[0].snap}))")
    pg.wait_for_timeout(400)
    assert pg.evaluate("RES_KARTY.size") == 0
    assert pg.evaluate("document.querySelectorAll('#res .it').length") == 0
    assert pg.evaluate("$('#dalsiKroky').style.display") == "none"
    assert not chyby, chyby


def test_obnova_behem_behu_neztrati_kartu_ze_sleduj(stranka):
    """Obnovit (nebo start okna) během běhu: odpověď /api/vysledky je starší než karta, kterou mezitím přidal
    průběh – přestavění ji smazalo a odVys už byl za ní, takže se nevrátila."""
    pg, chyby = stranka
    pg.evaluate("window.__auto=true; window.__srv.vys=[%s,%s]; odLog=0; odVys=0; bezi(true); sleduj()"
                % (json.dumps(_v(0)), json.dumps(_v(1))))
    _cekej(pg, "RES_KARTY.size===2")
    pg.evaluate("obnovVysledky(true); 0")
    _cekej(pg, "window.__vys.length===1")
    pg.evaluate("window.__srv.vys.push(%s)" % json.dumps(_v(2, kon=True)))
    _cekej(pg, "RES_KARTY.size===3")
    pg.evaluate("window.__vys[0].r(window.__odp({vysledky:window.__vys[0].snap}))")
    pg.wait_for_timeout(2000)
    assert pg.evaluate("RES_KARTY.size") == 3
    assert pg.evaluate("document.querySelectorAll('#res .it').length") == 3
    assert pg.evaluate("$('#sKon').textContent") == "1" and pg.evaluate("$('#sOk').textContent") == "2"
    assert not chyby, chyby


def test_zmena_jazyka_na_popsat_prelozi_karty(stranka):
    """Přepnutí jazyka na obrazovce Popsat fotky: karty (OK / Kontrola / Načteno) zůstaly ve starém jazyce,
    dokud uživatel neodešel jinam a nevrátil se."""
    pg, chyby = stranka
    pg.evaluate("window.__srv.vys=[%s]; resVyprazdni(); pridejVysledky(window.__srv.vys); bezi(false)" % json.dumps(_v(0, kon=True)))
    assert pg.evaluate("document.querySelector('#res .it .b').textContent") == "KONTROLA"
    pg.click("#lang a[data-l=en]")
    _cekej(pg, "window.__vys.length>=1")
    pg.evaluate("window.__vys.forEach(x=>x.r(window.__odp({vysledky:x.snap})))")
    _cekej(pg, "document.querySelector('#res .it .b').textContent==='CHECK'")
    pg.click("#lang a[data-l=cs]")
    assert not chyby, chyby


def _zaznam(zid, foto, osoba):
    K.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    (K.ZAZNAMY / f"{zid}.json").write_text(json.dumps({"akce": "x", "soubor": foto.name, "cesta": str(foto), "subjekty": [
        {"x": 10, "b": [0.1, 0.1, 0.1, 0.1], "osoba": osoba, "hlavni": True}]}), encoding="utf-8")


def test_pomaly_cely_prehled_neprepise_novejsi_ulozeni(monkeypatch):
    """Přepočet / návrat na Popsat čte celý přehled mimo zámek (sekundy). Uložení v Kontrole mezitím obnoví
    svou fotku – starší celé čtení ji pak nesmí přepsat původními hodnotami."""
    N.vytvor_slozky()
    fotky = []
    for i in range(3):
        f = N.VSTUP / f"r{i}.jpg"
        f.write_bytes(b"\xff\xd8\xff")
        fotky.append(f)
        _zaznam(f"r{i}", f, f"stary {i}")
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = [{"id": f"r{i}", "cesta": str(f), "soubor": f.name, "jmena": []} for i, f in enumerate(fotky)]
    puv = K.zmeny_vysledku
    precteno, pust = threading.Event(), threading.Event()

    def pomale(v):
        out = puv(v)
        if len(v) > 1:                    # celý přehled: přečteno, ještě nepřepsáno
            precteno.set()
            pust.wait(5)
        return out
    monkeypatch.setattr(K, "zmeny_vysledku", pomale)
    vysl = {}
    th = threading.Thread(target=lambda: vysl.setdefault("r", server.obnov_prehled(zmizele=True)))
    th.start()
    try:
        assert precteno.wait(5)
        _zaznam("r1", fotky[1], "novy")             # Kontrola uložila
        server.obnov_prehled(jen_id="r1")
        assert server.ULOHA.vysledky[1]["jmena"] == ["novy"]
    finally:
        pust.set()
        th.join(10)
    assert server.ULOHA.vysledky[1]["jmena"] == ["novy"]
    assert server.ULOHA.vysledky[0]["jmena"] == ["stary 0"]
    assert vysl["r"][1]["jmena"] == ["novy"]
    server.ULOHA.reset()


def test_prubeh_vraci_kopie_polozek():
    """/api/prubeh serializuje mimo zámek; obnova přehledu (pod zámkem) mezitím mění tytéž slovníky
    -> „dictionary changed size during iteration“. Průběh proto musí dostat kopie."""
    server.ULOHA.reset()
    with server.ULOHA.zamek:
        server.ULOHA.vysledky = [{"id": "a", "soubor": "a.jpg"}]
    s = server.ULOHA.stav()
    assert s["vysledky"][0] == server.ULOHA.vysledky[0]
    assert s["vysledky"][0] is not server.ULOHA.vysledky[0]
    server.ULOHA.reset()
