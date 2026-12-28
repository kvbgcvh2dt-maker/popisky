"""Zápis z mobilu a stránka Soupiska ze zápisu: malé i velké displeje, dlouhé názvy, jména s HTML značkami."""
import time

from conftest import N, osoba, DATA
from popisky import historie_soupisek as HS, server, sprava as S, zapis_mobil as ZM
from test_120_zapis_z_mobilu import _kolega, _prohlizec_github, gh, svet, web   # noqa: F401

ZLE = "Jan <img src=x onerror=window.__xss=1> Bomba"
DLOUHE = "Maximilián Alexandr Konstantin Hohenzollern-Sigmaringen"
KLUB = "Tělovýchovná jednota Sokol Horní Dolní nad Dlouhou Řekou – ženy A"
KLUB2 = "FC <b onclick=window.__xss=1>Hosté</b>"
INFO = {"soutez": "Moravskoslezský krajský přebor starších žákyň – skupina B", "datum": time.strftime("%d.%m.%Y"), "kolo": "12", "misto": "Horní Dolní"}


def _tymy():
    lide = lambda p, jm: [{"kod": f"{p}{i + 1}", "cislo": str(i + 1), "jmeno": j, "post": "brankářka" if not i else "", "zahrnout": True} for i, j in enumerate(jm)]
    return [{"tym": "A", "nazev": KLUB, "klub": KLUB, "predpona": "T", "pripona": "z " + KLUB, "lide": lide("T", [DLOUHE, ZLE] + [f"Hráč Číslo{c}" for c in "ABCDEFGHIJ"])},
            {"tym": "B", "nazev": KLUB2, "klub": KLUB2, "predpona": "H", "pripona": "", "lide": lide("H", ["Petr Druhý", "Pavel Třetí"])}]


def test_stranka_zapisu_v_telefonu(gh, monkeypatch, web):
    from playwright.sync_api import sync_playwright
    odkaz, _d = _kolega(gh, monkeypatch)
    pr = [{"id": f"p{i}", "jmeno": j, "z": [{"klub": KLUB2, "cislo": "8"}], "do": KLUB, "cislo": "1", "zaskrtnuto": not i, "duvod": d, "radek": [0, i]}
          for i, (j, d) in enumerate([(DLOUHE, ""), (ZLE, "jmenovec")])]
    zid = "a" * 16
    monkeypatch.setattr(ZM, "pro_mobil", lambda: {
        "format": 1, "cekaji": [{"id": zid, "prijato": "2026-12-27T20:00:00", "nazev": KLUB + " - " + KLUB2, "chyba": "", "tymy": _tymy(), "info": INFO, "sport": "Hokej", "prestupy": pr}],
        "historie": [{"id": "h1", "nazev": KLUB + " - " + KLUB2, "info": INFO, "sport": ZLE, "upraveno": "", "nahrano": True, "tymy": _tymy()}],
        "vysledky": {zid: {"ok": False, "text": ZLE, "kdy": "2099-01-01T00:00:00"}}, "sporty": ["Hokej", ZLE]})
    ZM.stahni()
    chyby, spatne = [], []
    with sync_playwright() as p:
        b = p.webkit.launch()
        for sirka, vyska in ((320, 568), (430, 932), (844, 390)):
            ctx = b.new_context(viewport={"width": sirka, "height": vyska}, has_touch=True, is_mobile=True, color_scheme="dark" if sirka == 430 else "light")
            pg = ctx.new_page(); pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.route("https://api.github.com/**", _prohlizec_github(gh))
            pg.goto(web + "zapis.html#" + odkaz.split("#")[1])

            def zkus(kde):
                pg.wait_for_timeout(100)
                r = pg.evaluate("""()=>({sirka:document.documentElement.scrollWidth,
                  male:[...document.querySelectorAll('button,a.btn,label.btn,input[type=text],select')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height<43.5}).map(e=>e.id||e.textContent.slice(0,20)),
                  pismo:[...document.querySelectorAll('input[type=text],select')].filter(e=>parseFloat(getComputedStyle(e).fontSize)<16).map(e=>e.id),
                  siroke:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,4).map(e=>e.tagName+'.'+e.className+'#'+e.id+':'+Math.round(e.getBoundingClientRect().right)),ven:[...document.querySelectorAll('.card,.card b,.card small,.tymy button')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>e.textContent.slice(0,30))})""")
                if r["sirka"] > sirka or r["male"] or r["pismo"] or r["ven"]:
                    spatne.append((sirka, kde, r))
                pg.screenshot(path=f"/tmp/zap-{sirka}-{kde}.png", full_page=True)
            pg.wait_for_selector("[data-k]"); zkus("uvod")
            pg.click("[data-k]"); pg.wait_for_selector("#kOk"); zkus("kontrola")
            pg.click('[data-t="1"]'); zkus("tym2")
            pg.click("#zpet"); pg.click("[data-h]"); pg.wait_for_selector("#kody"); zkus("historie")
            assert pg.evaluate("window.__xss") is None
            ctx.close()
        b.close()
    assert not chyby and not spatne, (chyby, spatne)


def test_stranka_soupiska_v_malem_okne():
    from playwright.sync_api import sync_playwright
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    for k in (KLUB, "FC Rival s velmi dlouhým názvem z Horní Dolní"):
        S.vytvor_klub(k, "Hokej")
    osoba(DLOUHE, "Hokej", DATA / "obama.jpg")
    S._zapis_soupisku("FC Rival s velmi dlouhým názvem z Horní Dolní", [("77", DLOUHE, ""), ("78", "Hráč ČísloA", "")])
    HS.uloz("", _tymy(), INFO, s_funkci=True, sport="Hokej", soubor="x.txt", nahrano=True, akce=None, zpusob="", puvodni_soubor="x.jpg")
    srv, port = server.spust_server(0)
    chyby, spatne = [], []
    try:
        with sync_playwright() as p:
            b = p.webkit.launch()
            pg = b.new_page(viewport={"width": 940, "height": 640})
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/?k={server.SPUSTECI_KLIC}"); pg.wait_for_timeout(600)
            for jz in ("cs", "en", "sk", "hu"):
                pg.evaluate("j=>document.querySelector(`#lang a[data-l=${j}]`).click()", jz)
                pg.evaluate("()=>ukaz('zapis')"); pg.wait_for_selector("#zpHistorie [data-o]")

                def zkus(kde):
                    for sirka in (940, 1100, 1300, 1600):
                        pg.set_viewport_size({"width": sirka, "height": 640}); pg.wait_for_timeout(80)
                        r = pg.evaluate("""()=>{const m=document.querySelector('main'),h=m.getBoundingClientRect().right;
                          return {pretek:m.scrollWidth-m.clientWidth, ven:[...document.querySelectorAll('#p-zapis .card,#p-zapis .btn,#p-zapis .zp-hk,#p-zapis input[type=text],#p-zapis h1')]
                            .filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>h+1&&!e.closest('[style*=overflow]')}).map(e=>e.id||e.className)}}""")
                        if r["pretek"] > 1 or r["ven"]:
                            spatne.append((jz, kde, sirka, r))
                        pg.screenshot(path=f"/tmp/soup-{jz}-{kde}-{sirka}.png")
                zkus("uvod")
                pg.click("#zpHistorie [data-o]"); pg.wait_for_selector("#zpPrestupy .zpr-i"); zkus("otevreno")
                assert pg.locator("#zpPrestupy .zpr-i").count() == 2
                pg.evaluate("()=>{ZP_ZMENA=false;zpZrusit()}")
            assert pg.evaluate("window.__xss") is None
            b.close()
    finally:
        srv.shutdown()
    assert not chyby and not spatne, (chyby, spatne)
