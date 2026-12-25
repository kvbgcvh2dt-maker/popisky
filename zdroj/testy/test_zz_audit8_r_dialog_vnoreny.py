"""Audit 8 R: potvrzovací okno otevřené z tlačítka jiného okna (Smazat osobu v okně osoby) musí jít ovládat.
dialog() drží u běžící akce tlačítka #dlg.dataset.busy – vnořené okno se kreslí do téhož #dlg, takže jeho
tlačítka i Esc dřív nereagovala (okno nešlo zavřít ani potvrdit)."""
import time
from conftest import N, DATA, osoba
from popisky import server


def test_smazat_osobu_z_okna_osoby():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    osoba("Jan Novák", "Hokej", DATA / "obama.jpg")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="db"]'); pg.wait_for_timeout(900)
            pg.evaluate("()=>{editOsoba('Jan Novák')}"); pg.wait_for_timeout(900)
            pg.click("#dlg .btn.dng"); pg.wait_for_timeout(400)          # Smazat osobu → potvrzení
            assert pg.locator("#ovl.on").count() == 1
            pg.click("#dlg .btns .btn.red"); pg.wait_for_timeout(1500)   # Smazat
            konec = time.time() + 10
            while time.time() < konec and (N.TVARE / "Hokej" / "Jan Novák").exists():
                pg.wait_for_timeout(200)
            assert not (N.TVARE / "Hokej" / "Jan Novák").exists(), "potvrzení smazání nereagovalo"
            assert pg.locator("#ovl.on").count() == 0
            # Zrušit ve vnořeném potvrzení zavře okno
            osoba("Petr Starý", "Hokej", DATA / "obama.jpg")
            pg.evaluate("()=>{nactiDb()}"); pg.wait_for_timeout(700)
            pg.evaluate("()=>{editOsoba('Petr Starý')}"); pg.wait_for_timeout(900)
            pg.click("#dlg .btn.dng"); pg.wait_for_timeout(400)
            pg.click("#dlg .btns .btn:not(.red)"); pg.wait_for_timeout(400)
            assert pg.locator("#ovl.on").count() == 0
            assert (N.TVARE / "Hokej" / "Petr Starý").exists()
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
