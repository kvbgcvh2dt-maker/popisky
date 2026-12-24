"""2.8.7: kluby stejného sportu mají různé, dobře odlišitelné barvy."""
from conftest import N
from popisky import server, sporty

FOTBAL = ["1.FC Slovácko", "AC Sparta Praha", "Bohemians Praha 1905", "FC Baník Ostrava", "FC Hradec Králové",
          "FC Slovan Liberec", "FC Viktoria Plzeň", "FC Zbrojovka Brno", "FC Zlín", "FK Jablonec", "FK Mladá Boleslav",
          "FK Pardubice", "FK Teplice", "SK Artis Brno", "SK Sigma Olomouc", "SK Slavia Praha"]
HOKEJ = ["BK Mladá Boleslav", "Bílí Tygři Liberec", "HC Dynamo Pardubice", "HC Energie Karlovy Vary", "HC Kometa Brno",
         "HC Litvínov", "HC Oceláři Třinec", "HC Olomouc", "HC Sparta Praha", "HC Verva Litvínov", "HC Vítkovice Ridera",
         "HC Škoda Plzeň", "Motor České Budějovice", "Mountfield HK", "Rytíři Kladno"]


def test_ruzne_barvy_ve_sportu():
    from playwright.sync_api import sync_playwright
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    for k in FOTBAL + HOKEJ:
        (N.SOUPISKY / f"{k}.csv").write_text("7;Jan Hrac\n", encoding="utf-8")
    sporty.uloz_kluby({**{k: "Fotbal" for k in FOTBAL}, **{k: "Hokej" for k in HOKEJ}})
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800)
            pg.evaluate("nactiDb()"); pg.wait_for_timeout(800)
            for skup in (FOTBAL, HOKEJ):
                barvy = pg.evaluate("n=>n.map(x=>barvaZNazvu(x))", skup)
                assert len(set(barvy)) == len(barvy), barvy
                assert all(b_.startswith("#") and len(b_) == 7 for b_ in barvy)
            # přidání klubu nezmění barvy ostatních (kromě případné kolize)
            pred = pg.evaluate("n=>n.map(x=>barvaZNazvu(x))", FOTBAL)
            pg.evaluate("DB.kluby.push({nazev:'FC Novy Klub',sport:'Fotbal'})")
            po = pg.evaluate("n=>n.map(x=>barvaZNazvu(x))", FOTBAL)
            assert sum(a != b_ for a, b_ in zip(pred, po)) <= 1
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()
