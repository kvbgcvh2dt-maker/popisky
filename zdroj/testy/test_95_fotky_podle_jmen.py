"""2.8.1: „Přidat fotky podle názvů“ – viktor_budinsky.jpg se uloží k Viktoru Budínskému (bez diakritiky,
obrácené pořadí, stejné jméno ve dvou klubech podle klubu, odkud se importuje; podruhé se nic nezdvojí)."""
import shutil
from conftest import N, DATA, osoba
from popisky import server
from popisky.databaze import Databaze


def test_fotky_podle_nazvu(tmp_path):
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "FC Banik Ostrava.csv").write_text("1;Viktor Budínský\n2;Jiří Boula\n3;Jan Novák\n", encoding="utf-8")
    (N.SOUPISKY / "HC Jiny.csv").write_text("3;Jan Novák\n", encoding="utf-8")
    osoba("Petr Stary", "Politici", DATA / "obama.jpg")
    soubory = []
    for n, src in (("viktor_budinsky.jpg", "obama.jpg"), ("boula_jiri.jpg", "biden.jpg"), ("neznamy_clovek.jpg", "obama2.jpg")):
        shutil.copy(DATA / src, tmp_path / n); soubory.append(str(tmp_path / n))
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            for _kolo in range(2):                                  # podruhé stejné fotky → nic nového
                with pg.expect_file_chooser() as fc:
                    pg.evaluate("()=>{fotkyPodleJmen('FC Banik Ostrava')}")
                fc.value.set_files(soubory); pg.wait_for_timeout(600)
                txt = pg.inner_text("#dlg")
                assert "Viktor Budínský" in txt and "Jiří Boula" in txt and ("zkontrolovat jméno" in txt or "Neznamy Clovek" in txt)   # 2.8.2: neznámý se založí
                pg.click("#dlg .btn.pri"); pg.wait_for_timeout(2500)
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
    db = Databaze()
    assert len(db.osoba("Viktor Budínský").reference) == 1 and len(db.osoba("Jiří Boula").reference) == 1
    assert db.osoba("Viktor Budínský").klub == "FC Banik Ostrava"
