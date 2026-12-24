"""Audit 6 U: odezva tlačítek v Databázi a Editaci databáze (Správa).

- hledání duplicit (/api/sprava_sdileni po každé akci Správy, po sloučení osob) bez porovnání každého s každým –
  stejné výsledky jako dřív, u 1300 osob zlomek sekundy místo ~12 s,
- tlačítko v okně je během čekání na server vypnuté, okno se zavře až po odpovědi, druhé kliknutí / Enter nic
  neodešle podruhé (přejmenovat / sloučit / smazat klub, přestup, smazat osoby, sloučit osoby, Správa),
- po změně se galerie osob nepřestaví celá (nezměněné karty zůstanou i s načtenou fotkou),
- víc souběžných nactiDb() = nejvýš dvě načtení přehledu,
- vše v Chromiu i WebKitu (engine okna aplikace na Macu), bez chyb JS.
"""
import random
import shutil
import time

import pytest
from conftest import N, DATA, osoba, akce
from popisky import server, duplicity as D


# ------------------------------------------------------------------ duplicity
def _stare_pary(jmena):
    return [(i, j, D._podobne(jmena[i], jmena[j])) for i in range(len(jmena)) for j in range(i + 1, len(jmena))
            if D._podobne(jmena[i], jmena[j])]


def _nahodna_jmena(rnd, n):
    J = "Jan Petr Tomáš Martin Jakub Lukáš Ondřej David Jana Petra Eva Adéla Šimon Kryštof".split()
    P = "Novák Nováková Svoboda Novotný Dvořák Černý Marek Mareš Kovář Kovářová Holub Holubová Laštůvka Baroš Procházka".split()
    out = []
    for _ in range(n):
        x = f"{rnd.choice(J)} {rnd.choice(P)}"
        r = rnd.random()
        if r < 0.1:
            x = x.upper()
        elif r < 0.2:
            x = " ".join(reversed(x.split()))
        elif r < 0.3:
            x = x[:-1]
        elif r < 0.35:
            x = "Al " + x
        elif r < 0.4:
            x = "Xy"
        elif r < 0.42:
            x = ""
        elif r < 0.45:
            x = x.replace("a", "á", 1)
        out.append(x)
    return out


# duplicity: rovnocenné testy jsou v test_zz_audit6_s_duplicity.py (sloučeno s auditem 6 S)


def test_podobna_jmena_beze_zmeny():
    for j in ("Jan Novak", "Novák Jan", "Petr Svoboda"):
        osoba(j, "Fotbal", DATA / "obama_small.jpg")
    assert D.podobna_jmena("Jan Novák") == ["Jan Novak", "Novák Jan"]
    assert D.podobna_jmena("Petr Svobodá") == ["Petr Svoboda"]


# ------------------------------------------------------------------ UI
def _data(n_hracu=60):
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    N.nastav_hodnotu("JAZYK_POPISKU_DOTAZ", "ano")
    tvar = (DATA / "obama_small.jpg").read_bytes()
    for k, sport in enumerate(("Fotbal", "Hokej", "Hokej")):
        klub = f"{'FC' if sport == 'Fotbal' else 'HC'} Tym{k}"
        radky = []
        for i in range(n_hracu // 3):
            jm = f"Hrac{k}x{i:02d} Prijmeni"
            radky.append(f"{i + 1};{jm}\n")
            d = N.TVARE / sport / jm
            d.mkdir(parents=True, exist_ok=True)
            (d / "0.jpg").write_bytes(tvar)
        (N.SOUPISKY / f"{klub}.csv").write_text("".join(radky), encoding="utf-8")
    osoba("Jan Novak", "Politici", DATA / "obama_small.jpg", strana="Strana A")
    osoba("Jan Novák", "Politici", DATA / "obama_small.jpg", strana="Strana A")
    akce("Zapas", popisek="Zápas. [[Na snímku %JMENA%.]]")


@pytest.fixture
def pomaly_server(monkeypatch):
    """Server, který na změny v databázi odpovídá 0,7 s (jako velká databáze) – je vidět, co dělá okno mezitím."""
    puvodni = server.Handler.do_POST

    def do_POST(self):
        if self.path.startswith(("/api/sprava", "/api/sprava_sdileni")):
            time.sleep(0.7)
        return puvodni(self)
    monkeypatch.setattr(server.Handler, "do_POST", do_POST)
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    from popisky import spravci as SP
    monkeypatch.setattr(SP, "jsem_spravce", lambda: True)
    N.nastav_hodnotu("SPRAVCE_OZNAMENO", "ano")
    _data()
    srv, port = server.spust_server(0)
    yield port
    srv.shutdown()


def _prohlizec(pw, jmeno):
    try:
        return getattr(pw, jmeno).launch()
    except Exception:
        pytest.skip(f"{jmeno} pro Playwright není nainstalovaný")


OTEVRENO = "()=>document.querySelector('#ovl').classList.contains('on')"


def _ceka_v_okne(pg, posli, klik="#dlg .btns .btn.pri", dvakrat=True):
    """Klik na potvrzovací tlačítko: hned vypnuté, okno otevřené, dokud server neodpoví; druhý klik / Enter nic nepošle."""
    pred = len(posli)
    pg.click(klik)
    pg.wait_for_timeout(150)
    assert pg.evaluate("()=>document.querySelector('#ovl').classList.contains('on')"), "okno se zavřelo dřív, než server odpověděl"
    assert pg.evaluate("s=>document.querySelector(s).disabled", klik), "tlačítko během čekání není ve stavu čekání"
    assert pg.evaluate("()=>!!document.querySelector('#dlg').dataset.busy")
    if dvakrat:
        pg.evaluate("s=>document.querySelector(s).click()", klik)        # i vypnuté tlačítko „kliknuté“ skriptem
        pg.keyboard.press("Enter")
    pg.wait_for_function("()=>!document.querySelector('#ovl').classList.contains('on')", timeout=10000)
    pg.wait_for_timeout(300)
    return len(posli) - pred


@pytest.mark.parametrize("prohl", ["chromium", "webkit"])
def test_tlacitka_cekaji_v_okne_a_neodesilaji_dvakrat(pomaly_server, prohl):
    from playwright.sync_api import sync_playwright
    port = pomaly_server
    with sync_playwright() as pw:
        b = _prohlizec(pw, prohl)
        pg = b.new_page(viewport={"width": 1500, "height": 950})
        chyby, posli = [], []
        pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.on("request", lambda r: posli.append((r.url, r.post_data or "")) if r.method == "POST" and "/api/sprava" in r.url else None)
        pg.goto(f"http://127.0.0.1:{port}/")
        pg.wait_for_timeout(900)
        if pg.evaluate(OTEVRENO):
            pg.keyboard.press("Escape")
        pg.click("nav a[data-p='db']")
        pg.wait_for_function("()=>document.querySelectorAll('#dbOsoby [data-j]').length>=60")
        op = lambda: [p for _u, p in posli]

        # přejmenovat klub (zeptej)
        pg.click("#dbTabs a[data-tab='kluby']"); pg.wait_for_selector('#dbKluby .kl[data-k="HC Tym1"]')
        pg.evaluate("()=>document.querySelector('#dbKluby .kl[data-k=\"HC Tym1\"] [data-a=\"ren\"]').click()")
        pg.wait_for_function(OTEVRENO); pg.fill("#dlgIn", "HC Tym1 Novy")
        assert _ceka_v_okne(pg, posli) == 1
        assert sum('"prejmenuj_klub"' in p for p in op()) == 1
        pg.wait_for_selector('#dbKluby .kl[data-k="HC Tym1 Novy"]')

        # chyba ze serveru: okno zůstane otevřené s hláškou, tlačítka zase živá, nic se nepřejmenuje
        pg.route("**/api/sprava", lambda r: r.fulfill(status=400, content_type="application/json", body='{"chyba":"Testovaci chyba"}'))
        pg.evaluate("()=>document.querySelector('#dbKluby .kl[data-k=\"HC Tym2\"] [data-a=\"ren\"]').click()")
        pg.wait_for_function(OTEVRENO); pg.fill("#dlgIn", "HC Jiny")
        pg.click("#dlg .btns .btn.pri"); pg.wait_for_timeout(400)
        assert pg.evaluate(OTEVRENO)
        assert "Testovaci chyba" in pg.inner_text("#toast")
        assert not pg.evaluate("()=>document.querySelector('#dlg .btns .btn.pri').disabled")
        pg.unroute("**/api/sprava")
        pg.click("#dlg .btns button:not(.pri)"); pg.wait_for_timeout(200)
        assert not pg.evaluate(OTEVRENO)

        # sloučit kluby (slucDialog)
        pg.evaluate("()=>document.querySelector('#dbKluby .kl[data-k=\"HC Tym2\"] [data-a=\"sluc\"]').click()")
        pg.wait_for_function(OTEVRENO); pg.select_option("#slCil", "HC Tym1 Novy")
        n0 = sum('"sluc"' in p for p in op())
        assert _ceka_v_okne(pg, posli) == 1
        assert sum('"sluc"' in p for p in op()) == n0 + 1
        pg.wait_for_function("()=>!document.querySelector('#dbKluby .kl[data-k=\"HC Tym2\"]')")

        # přestup z výběru
        pg.click("#dbTabs a[data-tab='osoby']"); pg.wait_for_timeout(300)
        pg.evaluate("()=>{VYBER.clear();VYBER.add('Hrac0x01 Prijmeni');SEZ.osoby.kresli()}")
        pg.click("#selbar button[onclick^='prestupDlg']"); pg.wait_for_function(OTEVRENO); pg.wait_for_timeout(100)
        pg.select_option("#prKl", "HC Tym1 Novy"); pg.fill("#dlg .pr-c", "99")
        assert _ceka_v_okne(pg, posli, dvakrat=False) == 1
        pg.wait_for_function("()=>{const t=document.querySelector('#toast');return t.classList.contains('on')&&t.querySelector('button')}")
        assert pg.evaluate("()=>DB.osoby.find(o=>o.jmeno==='Hrac0x01 Prijmeni').klub") == "HC Tym1 Novy"

        # smazat vybrané osoby (potvrd)
        pg.evaluate("()=>{VYBER.clear();VYBER.add('Hrac0x02 Prijmeni');SEZ.osoby.kresli()}")
        pg.click("#selbar button[onclick^='smazVybrane']"); pg.wait_for_function(OTEVRENO)
        assert _ceka_v_okne(pg, posli, klik="#dlg .btns .btn.red") == 1
        pg.wait_for_function("()=>!document.querySelector('#dbOsoby [data-j=\"Hrac0x02 Prijmeni\"]')")
        assert pg.evaluate("()=>VYBER.size") == 0

        # Správa: sloučit osoby (duplicity) – Databáze se obnoví hned, nečeká na přehled Správy
        pg.evaluate("()=>{spSloucit('Jan Novak','Jan Novák')}"); pg.wait_for_function(OTEVRENO)
        assert _ceka_v_okne(pg, posli) == 1
        pg.wait_for_function("()=>!document.querySelector('#dbOsoby [data-j=\"Jan Novak\"]')", timeout=5000)

        # Správa: tlačítko mimo okno (Nejsou stejní) – vypnuté do odpovědi, druhý klik nic
        pg.evaluate("()=>{const d=document.createElement('div');d.id='testSp';d.innerHTML=`<button class=\"btn sm\" id=\"tNejsou\" onclick=\"spAkce({akce:'nejsou_stejni',a:'Hrac1x01 Prijmeni',b:'Hrac1x02 Prijmeni'})\">x</button>`;document.body.appendChild(d)}")
        n0 = sum('"nejsou_stejni"' in p for p in op())
        pg.click("#tNejsou"); pg.wait_for_timeout(150)
        assert pg.evaluate("()=>document.querySelector('#tNejsou').disabled")
        pg.evaluate("()=>document.querySelector('#tNejsou').click()")
        pg.wait_for_function("()=>!document.querySelector('#tNejsou').disabled", timeout=10000)
        pg.wait_for_timeout(200)
        assert sum('"nejsou_stejni"' in p for p in op()) == n0 + 1
        assert not chyby, chyby
        b.close()


@pytest.mark.parametrize("prohl", ["chromium", "webkit"])
def test_galerie_po_zmene_neprestavuje_vse_a_nacteni_se_slucuji(prohl):
    from playwright.sync_api import sync_playwright
    _data(90)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = _prohlizec(pw, prohl)
            pg = b.new_page(viewport={"width": 1500, "height": 950})
            chyby, prehledy = [], []
            pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.on("request", lambda r: prehledy.append(r.url) if "/api/prehled" in r.url else None)
            pg.goto(f"http://127.0.0.1:{port}/")
            pg.wait_for_timeout(900)
            if pg.evaluate(OTEVRENO):
                pg.keyboard.press("Escape")
            pg.click("nav a[data-p='db']")
            pg.wait_for_function("()=>document.querySelectorAll('#dbOsoby .gk[data-j]').length>=90")
            pg.evaluate("()=>document.querySelectorAll('#dbOsoby .gk[data-j]').forEach(g=>g.__puvodni=1)")
            # úprava jedné osoby (číslo) přes okno osoby
            pg.click('#dbOsoby .gk[data-j="Hrac1x05 Prijmeni"] .gk-i b'); pg.wait_for_function(OTEVRENO); pg.wait_for_timeout(300)
            pg.fill("#eCi", "77")
            pg.click("#dlg .btns .btn.pri")
            pg.wait_for_function("()=>{const c=document.querySelector('#dbOsoby .gk[data-j=\"Hrac1x05 Prijmeni\"] .gk-c');return c&&c.textContent==='#77'}")
            nove = pg.evaluate("()=>[...document.querySelectorAll('#dbOsoby .gk[data-j]')].filter(g=>!g.__puvodni).map(g=>g.dataset.j)")
            assert nove == ["Hrac1x05 Prijmeni"], nove           # dřív všech 90+ karet znovu
            # pořadí a počet odpovídá datům
            assert pg.evaluate("()=>[...document.querySelectorAll('#dbOsoby .gk[data-j]')].map(g=>g.dataset.j).join('|')===OS_SEZNAM.slice(0,OS_LIMIT).map(o=>o.jmeno).join('|')")
            # výběr: zaškrtnutí bez překreslení, pak Zrušit výběr → karty bez značky (karta se znovu použije, stav se srovná)
            pg.click('#dbOsoby .gk[data-j="Hrac0x03 Prijmeni"] .gk-chk')
            assert pg.evaluate("()=>document.querySelector('#dbOsoby .gk[data-j=\"Hrac0x03 Prijmeni\"]').classList.contains('vyb')")
            pg.evaluate("()=>{VYBER.clear();kresliOsoby()}")
            assert pg.evaluate("()=>document.querySelectorAll('#dbOsoby .gk.vyb, #dbOsoby .gk-chk.on').length") == 0
            pg.evaluate("()=>{VYBER.add('Hrac0x04 Prijmeni');kresliOsoby()}")
            assert pg.evaluate("()=>document.querySelector('#dbOsoby .gk[data-j=\"Hrac0x04 Prijmeni\"] .gk-chk').classList.contains('on')")
            pg.evaluate("()=>{VYBER.clear();kresliOsoby()}")
            # filtr a zpět: správné karty
            pg.fill("#fHledat", "Hrac2x"); pg.evaluate("()=>kresliOsoby()")
            assert pg.evaluate("()=>[...document.querySelectorAll('#dbOsoby .gk[data-j]')].every(g=>g.dataset.j.startsWith('Hrac2x'))")
            pg.fill("#fHledat", ""); pg.evaluate("()=>kresliOsoby()")
            assert pg.evaluate("()=>document.querySelectorAll('#dbOsoby .gk[data-j]').length") >= 90
            # tabulka a zpět do galerie
            pg.evaluate("()=>dbPohled('tabulka')"); assert pg.evaluate("()=>document.querySelectorAll('#dbOsoby tr[data-j]').length") >= 90
            pg.evaluate("()=>dbPohled('mrizka')"); assert pg.evaluate("()=>document.querySelectorAll('#dbOsoby .gk[data-j]').length") >= 90
            # tři souběžná nactiDb() → nejvýš dvě načtení přehledu, všechna doběhnou
            pg.wait_for_timeout(500)
            n0 = len(prehledy)
            pg.evaluate("()=>Promise.all([nactiDb(),nactiDb(),nactiDb()])")
            pg.wait_for_timeout(300)
            assert 1 <= len(prehledy) - n0 <= 2, prehledy[n0:]
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
