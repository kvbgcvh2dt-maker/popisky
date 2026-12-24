"""2.8.5: zkratka pro PM (CR) je vidět u týmů akce v Upravit popisek a jde tam změnit – platí pro klub všude."""
from conftest import N
from popisky import server, pm


def test_cr_u_tymu_akce():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    for kl in ("FC Banik Ostrava", "AC Sparta Praha"):
        (N.SOUPISKY / f"{kl}.csv").write_text("17;Jan Hrac\n" if kl.startswith("FC") else "9;Petr Hrac\n", encoding="utf-8")
    z = pm.nacti_zkratky(); z.update({"FC Banik Ostrava": "B", "AC Sparta Praha": "S"}); pm.uloz_zkratky(z)
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("ukaz('akce')"); pg.wait_for_timeout(400)
            pg.evaluate("pridejTym({klub:'FC Banik Ostrava'}); pridejTym({klub:'AC Sparta Praha'})"); pg.wait_for_timeout(300)
            assert pg.evaluate("[...document.querySelectorAll('#aTymy .tz')].map(i=>i.value)") == ["B", "S"]
            # změna na stejné písmeno → varování, uloženo pro klub
            pg.evaluate("()=>{const i=document.querySelectorAll('#aTymy .tz')[1]; i.value='b'; i.dispatchEvent(new Event('change'))}"); pg.wait_for_timeout(800)
            assert pm.nacti_zkratky()["AC Sparta Praha"] == "b"
            assert pg.evaluate("$('#aTymyZk').style.display") != "none"
            pg.evaluate("()=>{const i=document.querySelectorAll('#aTymy .tz')[1]; i.value='SP'; i.dispatchEvent(new Event('change'))}"); pg.wait_for_timeout(800)
            assert pm.nacti_zkratky()["AC Sparta Praha"] == "SP" and pg.evaluate("$('#aTymyZk').style.display") == "none"
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
