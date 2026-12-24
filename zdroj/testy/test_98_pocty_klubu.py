"""2.8.3: karta klubu – „Pozná podle tváře“ se počítá ze všech lidí klubu (i bez čísla: trenéři, realizační tým,
hráči bez čísla z importu), takže nikdy nevyjde víc, než kolik lidí klub má (dřív „37 z 31“)."""
import shutil
from conftest import N, DATA
from popisky import server, sprava as S


def test_pocty_klubu(tmp_path):
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "HC Test.csv").write_text("".join(f"{i};Hrac Cislo{i}\n" for i in range(1, 32)), encoding="utf-8")
    zal, chyby = S.zaloz_z_importu([{"jmeno": f"Trener Bez{i}", "klub": "HC Test"} for i in range(1, 7)])
    assert len(zal) == 6 and not chyby, chyby
    fotky = [DATA / "obama.jpg", DATA / "obama2.jpg", DATA / "biden.jpg"]
    for i in range(1, 32):
        S.pridej_fotku(f"Hrac Cislo{i}", "f.jpg", fotky[i % 3].read_bytes(), "Hokej")
    for j in zal:
        S.pridej_fotku(j, "f.jpg", fotky[0].read_bytes(), "Hokej")
    kl = next(k for k in S.prehled()["kluby"] if k["nazev"] == "HC Test")
    assert (kl["pocet"], kl["vsech"], kl["s_tvari"]) == (31, 37, 37), kl
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            pg.evaluate("()=>{prepniTab('kluby')}"); pg.wait_for_timeout(800)
            karta = pg.inner_text('.kl[data-k="HC Test"]')
            assert "Hráčů v soupisce: 31 + 6 bez čísla" in karta, karta
            assert "Pozná podle tváře 37 z 37" in karta, karta
            assert "+31 dalších" in karta, karta
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
