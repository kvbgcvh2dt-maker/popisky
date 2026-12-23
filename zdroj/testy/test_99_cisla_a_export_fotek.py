"""2.8.3: 34_Jméno_Příjmení.jpg – číslo dresu z názvu i u hráčů, kteří už v databázi jsou (doplnit / změnit zaškrtnutím /
obsazené číslo nepřepsat), a „Exportovat fotky tváří“ klubu ve stejném formátu (zpětný import nic nezdvojí)."""
import json, shutil
from pathlib import Path
from conftest import N, DATA
from popisky import server, sprava as S
from popisky.databaze import Databaze


def _soupiska():
    return (N.SOUPISKY / "HC Test.csv").read_text(encoding="utf-8")


def _cekej_toast(pg, text, limit=30):
    """Čeká, až lišta dole ukáže výsledek (pod zátěží ukládání trvá déle)."""
    import time
    konec = time.time() + limit
    while time.time() < konec:
        if text in pg.inner_text("#toast"):
            return pg.inner_text("#toast")
        pg.wait_for_timeout(250)
    return pg.inner_text("#toast")


def test_cisla_a_export(tmp_path):
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "HC Test.csv").write_text("1;Viktor Budínský\n2;Jiří Boula\n12;Petr Starý\n", encoding="utf-8")
    zal, _ = S.zaloz_z_importu([{"jmeno": "Jan Bez", "klub": "HC Test"}])
    assert zal == ["Jan Bez"]
    vstup = tmp_path / "vstup"; vstup.mkdir()
    for n, src in {"34_Jan_Bez.jpg": "obama.jpg", "7_Petr_Starý.jpg": "biden.jpg", "2_viktor_budinsky.jpg": "obama2.jpg",
                   "56_Nový_Hráč.jpg": "obama_small.jpg"}.items():
        shutil.copy(DATA / src, vstup / n)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            with pg.expect_file_chooser() as fc:
                pg.evaluate("()=>{fotkyPodleJmen('HC Test')}")
            fc.value.set_files([str(f) for f in sorted(vstup.iterdir())]); pg.wait_for_timeout(700)
            txt = pg.inner_text("#dlg")
            assert "doplní č. 34" in txt, txt                          # Jan Bez číslo nemá → doplní se samo
            assert "změnit na č. 7 (dosud 12)" in txt, txt             # Petr Starý má jiné → jen zaškrtnutím
            assert "č. 2 má Jiří Boula" in txt, txt                    # obsazené číslo se nepřepíše
            assert pg.input_value("#dlg .fpj-j") == "Nový Hráč"
            pg.locator("#dlg .fpj-cz").check()
            pg.click("#dlg .btn.pri")
            t = _cekej_toast(pg, "Přidáno"); assert "Čísla dresů: 2." in t, t
            # export fotek tváří klubu
            r = pg.evaluate("()=>api('/api/sprava',{op:'export_fotek_klubu',klub:'HC Test'})")
            assert r["pocet"] == 4 and r["bez_fotky"] == ["Jiří Boula"], r
            exp = Path(r["slozka"])
            assert sorted(f.name for f in exp.iterdir()) == ["1_Viktor_Budínský.jpg", "34_Jan_Bez.jpg", "56_Nový_Hráč.jpg", "7_Petr_Starý.jpg"]
            # zpětný import exportované složky: nic nového, nic zdvojeného, žádné změny čísel
            pg.evaluate("()=>{nactiDb()}"); pg.wait_for_timeout(800)
            with pg.expect_file_chooser() as fc:
                pg.evaluate("()=>{fotkyPodleJmen('HC Test')}")
            fc.value.set_files([str(f) for f in sorted(exp.iterdir())]); pg.wait_for_timeout(700)
            assert pg.locator("#dlg tr.fpj-novy").count() == 0 and pg.locator("#dlg .fpj-cz").count() == 0
            assert "doplní" not in pg.inner_text("#dlg")
            pg.click("#dlg .btn.pri")
            t = _cekej_toast(pg, "4 už tam byly"); assert "4 už tam byly" in t, t
            # tlačítko v menu klubu
            pg.evaluate("()=>{prepniTab('kluby')}"); pg.wait_for_timeout(700)
            karta = pg.locator('.kl[data-k="HC Test"]')
            karta.locator(".kl-vice").click(); pg.wait_for_timeout(200)
            assert karta.locator('[data-a="expf"]').is_visible()
            karta.locator('[data-a="expf"]').click()
            assert "Uloženo 4 fotek" in _cekej_toast(pg, "Uloženo 4 fotek")
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
    soup = _soupiska()
    assert "34;Jan Bez" in soup and "7;Petr Starý" in soup and "56;Nový Hráč" in soup, soup
    assert "1;Viktor Budínský" in soup and "2;Jiří Boula" in soup and "12;" not in soup, soup
    db = Databaze()
    assert sum(1 for o in db.osoby.values() if o.jmeno == "Jan Bez") == 1
    kl = next(k for k in S.prehled()["kluby"] if k["nazev"] == "HC Test")
    assert (kl["pocet"], kl["vsech"]) == (5, 5), kl                  # Jan Bez už není „bez čísla“ navíc
    for j in ("Jan Bez", "Petr Starý", "Viktor Budínský", "Nový Hráč"):
        assert len(S.fotky_osoby(j)) == 1, j
    from popisky.pm import export_kodu
    obsah = Path(export_kodu([("HC Test", "T")])).read_bytes().decode("utf-8", "ignore")   # Export pro PM (CR)
    assert "T34" in obsah and "Jan Bez" in obsah and "T56" in obsah and "Nový Hráč" in obsah and "T7" in obsah, obsah[:400]
