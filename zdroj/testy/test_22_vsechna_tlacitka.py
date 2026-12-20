"""Proklikání VŠECH tlačítek a ovládacích prvků na všech stránkách (česky v Chromiu i ve WebKitu – jádro okna na Macu;
ostatní jazyky hlídá test_9, tlačítka se v nich chovají stejně): žádná chyba JS, žádná chyba serveru 5xx,
každé tlačítko na kliknutí zareaguje (požadavek, dialog, změna stránky, toast nebo změna obsahu)."""
import json, shutil
import pytest
from playwright.sync_api import sync_playwright
from conftest import N, DATA, osoba, akce
from popisky import server, sprava as S
from popisky.zpracovani import Popisovac

STRANKY = ["popsat", "kontrola", "akce", "db", "zapis", "uceni", "nastaveni", "editace"]
# akce, které by v testu ukončily aplikaci nebo otevřely e-mail
VYNECHAT = ("kontakt(", "restart")


@pytest.fixture(scope="module")
def adresa():
    srv, port = server.spust_server()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


def _data():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg", strana="Demokraté")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    S.vytvor_klub("HC Vítkovice Ridera")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "17"})
    a = akce("Zápas", popisek="Utkání, %DATUM%. [[Na snímku %JMENA%.]]", tymy=[("HC Vítkovice Ridera", "")])
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "dva.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "dva.jpg", znovu=True)
    finally:
        p.zavri()


def _prvky(pg, stranka):
    return pg.evaluate("""(s) => {
      const sec = document.querySelector('#p-' + s);
      const vid = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
      const el = [...sec.querySelectorAll('button, .btn, .seg a, .chip, .kap, .swatch, summary, .x, label.sw')].filter(vid);
      return el.map((e, i) => { e.dataset.tid = s + '-' + i; return {id: s + '-' + i, text: (e.innerText || e.title || e.className).trim().slice(0, 40),
        onclick: e.getAttribute('onclick') || '', disabled: !!e.disabled}; });
    }""", stranka)


def _jdi(pg, s):
    if s == "editace":                       # stránka pro správce – v menu jen u správce
        pg.evaluate("ukaz('editace')")
    else:
        pg.click(f'nav a[data-p="{s}"]')


def _zavri_dialogy(pg):
    for _ in range(4):
        if not pg.evaluate("document.querySelector('#ovl').classList.contains('on')"):
            return
        b = pg.locator("#dlg .btns .btn:not(.pri):not(.red)")
        if b.count():
            b.last.click(timeout=2000)
        else:
            pg.keyboard.press("Escape")
            pg.evaluate("document.querySelector('#ovl').classList.remove('on'); document.querySelector('#dlg').classList.remove('tour')")
        pg.wait_for_timeout(150)


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_kazde_tlacitko_reaguje(adresa, monkeypatch, prohlizec):
    jazyk = "cs"
    monkeypatch.setattr(server, "_otevri", lambda *a: None)
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a: None)
    monkeypatch.setattr(server, "_vyber_slozku", lambda *a, **k: None)
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano"); N.nastav_hodnotu("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())
    N.nastav_hodnotu("JAZYK", jazyk)
    _data()
    chyby, serverove, pozadavky = [], [], []
    with sync_playwright() as p:
        try:
            b = getattr(p, __import__("os").environ.get("PROHLIZEC", prohlizec)).launch()
        except Exception:
            pytest.skip(f"{prohlizec} pro Playwright není nainstalovaný")
        pg = b.new_page(viewport={"width": 1400, "height": 950})
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.on("console", lambda m: chyby.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        pg.on("request", lambda r: pozadavky.append(r.url))
        pg.on("response", lambda r: serverove.append(f"{r.status} {r.url}") if r.status >= 500 else None)
        vybery = []
        pg.on("filechooser", lambda fc: vybery.append(1))   # výběr souboru se v testu jen otevře
        pg.route("**/api/restart", lambda r: r.abort())
        pg.goto(adresa); pg.wait_for_timeout(700)
        _zavri_dialogy(pg)
        nereaguje, bez_onclick, kliknuto = [], [], 0
        for s in STRANKY:
            _jdi(pg, s); pg.wait_for_timeout(300)
            if s == "db":
                taby = pg.eval_on_selector_all("#dbTabs a", "els => els.map(e => e.dataset.tab)")
            else:
                taby = [None]
            for tab in taby:
                if tab:
                    pg.click(f'#dbTabs a[data-tab="{tab}"]'); pg.wait_for_timeout(250)
                for prv in _prvky(pg, s):
                    if prv["disabled"] or any(v in prv["onclick"] for v in VYNECHAT):
                        continue
                    if not pg.evaluate(f"document.querySelector('#p-{s}').classList.contains('on') || getComputedStyle(document.querySelector('#p-{s}')).display !== 'none'"):
                        _jdi(pg, s); pg.wait_for_timeout(200)
                        if tab:
                            pg.click(f'#dbTabs a[data-tab="{tab}"]'); pg.wait_for_timeout(150)
                    loc = pg.locator(f'[data-tid="{prv["id"]}"]')
                    if not loc.count() or not loc.first.is_visible() or not loc.first.is_enabled():
                        continue
                    pred = pg.evaluate("[document.body.innerHTML.length, (document.querySelector('.page.on')||{}).id, location.hash, document.querySelector('#toast').className + document.querySelector('#toast').textContent + (document.querySelector('#toast')._t||0)]")
                    n_poz, n_vyb = len(pozadavky), len(vybery)
                    try:
                        loc.first.click(timeout=2500)
                    except Exception as e:
                        nereaguje.append(f"{s}/{tab}: {prv['text']} – nelze kliknout ({str(e)[:60]})")
                        continue
                    kliknuto += 1
                    pg.wait_for_timeout(250)
                    po = pg.evaluate("[document.body.innerHTML.length, (document.querySelector('.page.on')||{}).id, location.hash, document.querySelector('#toast').className + document.querySelector('#toast').textContent + (document.querySelector('#toast')._t||0)]")
                    dialog = pg.evaluate("document.querySelector('#ovl').classList.contains('on')")
                    if po == pred and len(pozadavky) == n_poz and len(vybery) == n_vyb and not dialog:
                        (nereaguje if prv["onclick"] else bez_onclick).append(f"{s}/{tab}: {prv['text']}")
                    _zavri_dialogy(pg)
        b.close()
    assert kliknuto > 60, kliknuto
    assert not chyby, chyby
    assert not serverove, serverove
    assert not nereaguje, nereaguje
    print("BEZ VIDITELNE REAKCE (obsluha v JS):", bez_onclick)
