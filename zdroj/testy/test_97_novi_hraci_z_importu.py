"""2.8.2: „Přidat fotky podle názvů“ – hráči, kteří v databázi nejsou, se založí rovnou do týmu
(jméno z názvu souboru jde opravit, číslo dresu z 23_jmeno_prijmeni.jpg, značka Nový, tlačítko Vrátit).
Opakovaný import týchž fotek nic nezdvojí."""
import json, shutil
from conftest import N, DATA, osoba
from popisky import server, nove, sprava as S
from popisky.databaze import Databaze


def _priprav():
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "FC Banik Ostrava.csv").write_text("1;Viktor Budínský\n2;Jiří Boula\n23;Jan Obsazený\n", encoding="utf-8")
    (N.SOUPISKY / "HC Jiny.csv").write_text("3;Jan Novák\n", encoding="utf-8")


def _otevri_import(pg, soubory, klub="FC Banik Ostrava"):
    with pg.expect_file_chooser() as fc:
        pg.evaluate(f"()=>{{fotkyPodleJmen({json.dumps(klub)})}}")
    fc.value.set_files(soubory); pg.wait_for_timeout(700)


def _cekej_toast(pg, text, limit=30):
    """Čeká, až lišta dole ukáže výsledek (pod zátěží ukládání trvá déle)."""
    import time
    konec = time.time() + limit
    while time.time() < konec:
        if text in pg.inner_text("#toast"):
            return pg.inner_text("#toast")
        pg.wait_for_timeout(250)
    return pg.inner_text("#toast")


def test_novi_hraci(tmp_path):
    from playwright.sync_api import sync_playwright
    _priprav()
    zdroje = {"viktor_budinsky.jpg": "obama.jpg", "23_matous_babka.jpg": "obama2.jpg", "vlasiy_sinyavskiy.jpg": "biden.jpg",
              "vít_škrkoň.jpg": "obama_small.jpg", "7_ondrej_novy.jpg": "two_people.jpg"}
    soubory = []
    for n, src in zdroje.items():
        shutil.copy(DATA / src, tmp_path / n); soubory.append(str(tmp_path / n))
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            _otevri_import(pg, soubory)
            dlg = pg.locator("#dlg")
            jmena = pg.eval_on_selector_all("#dlg .fpj-j", "e=>e.map(x=>x.value)")
            assert "Matouš Babka" in jmena and "Vlasiy Sinyavskiy" in jmena and "Vít Škrkoň" in jmena and "Ondrej Novy" in jmena, jmena
            stitky = pg.eval_on_selector_all("#dlg .fpj-b", "e=>e.map(x=>x.className+'|'+x.textContent)")
            assert any(" w|zkontrolovat jméno · č. 23" in s for s in stitky), stitky          # příjmení bez diakritiky = ke kontrole
            assert any(s.endswith(" g|nový") for s in stitky), stitky                  # Vít Škrkoň – s diakritikou v názvu
            assert pg.input_value("#fpjTym") == "FC Banik Ostrava"
            assert "(4)" in dlg.locator(".btns .btn.pri").inner_text()
            # oprava jména jedním kliknutím, Ondřeje nechci (odškrtnout) → tlačítko ukáže 3
            pg.fill("#dlg tr.fpj-novy:has(input[value='Matouš Babka']) .fpj-j", "Matouš Bábka")
            pg.locator("#dlg tr.fpj-novy").filter(has_text="7_ondrej_novy.jpg").locator("input[type=checkbox]").uncheck()
            pg.wait_for_timeout(150)
            assert "(3)" in dlg.locator(".btns .btn.pri").inner_text()
            pg.click("#dlg .btn.pri")
            toast = _cekej_toast(pg, "Vrátit")
            assert "Založeno nových hráčů: 3" in toast and "Vrátit" in toast, toast
            # podruhé stejné fotky: všichni už jsou v databázi, nic nového, nic se nezdvojí
            _otevri_import(pg, soubory[:4])
            assert pg.locator("#dlg tr.fpj-novy").count() == 0
            assert "Matouš Bábka" in pg.inner_text("#dlg")
            pg.click("#dlg .btn.pri")
            t = _cekej_toast(pg, "4 už tam byly"); assert "4 už tam byly" in t, t
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
    db = Databaze()
    for j in ("Viktor Budínský", "Matouš Bábka", "Vlasiy Sinyavskiy", "Vít Škrkoň"):
        assert len(S.fotky_osoby(j)) == 1, (j, S.fotky_osoby(j))
    assert db.osoba("Matouš Bábka").klub == "FC Banik Ostrava"
    assert db.osoba("Vlasiy Sinyavskiy").klub == "FC Banik Ostrava"            # bez čísla – jako trenér
    soup = (N.SOUPISKY / "FC Banik Ostrava.csv").read_text(encoding="utf-8")
    assert "Matouš Bábka" not in soup or "23;Matouš Bábka" not in soup        # 23 má Jan Obsazený → bez čísla
    assert db.osoba("Ondrej Novy") is None
    assert {"Matouš Bábka", "Vlasiy Sinyavskiy", "Vít Škrkoň"} <= {v["jmeno"] for v in nove.nacti().values()}


def test_cislo_a_vratit(tmp_path):
    from playwright.sync_api import sync_playwright
    _priprav()
    shutil.copy(DATA / "obama2.jpg", tmp_path / "17_matej_chalus.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            _otevri_import(pg, [str(tmp_path / "17_matej_chalus.jpg")])
            assert pg.input_value("#dlg .fpj-j") == "Matěj Chalus"
            pg.click("#dlg .btn.pri"); _cekej_toast(pg, "Vrátit")
            assert "17;Matěj Chalus" in (N.SOUPISKY / "FC Banik Ostrava.csv").read_text(encoding="utf-8")
            assert len(S.fotky_osoby("Matěj Chalus")) == 1
            osoba("Petr Stary", "Politici", DATA / "obama.jpg")
            r = pg.evaluate("()=>api('/api/sprava',{op:'zrus_zalozene',jmena:['Petr Stary']})")
            assert r.get("smazano") == 0                       # Vrátit smí jen hráče, které import právě založil
            pg.click("#toast button")
            assert "odebraní" in _cekej_toast(pg, "odebraní")
            b.close()
    finally:
        srv.shutdown()
    assert Databaze().osoba("Matěj Chalus") is None
    assert "Matěj Chalus" not in (N.SOUPISKY / "FC Banik Ostrava.csv").read_text(encoding="utf-8")
    assert len(S.fotky_osoby("Petr Stary")) == 1
