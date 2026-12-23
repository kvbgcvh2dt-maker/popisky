"""Audit B (23. 12. 2026): opravy správce (přejmenování, čísla dresů, smazání klubu) u kolegy po synchronizaci –
kódy a soubory Code replacements pro Photo Mechanic, změna jen velkých písmen, hráč ve dvou soupiskách."""
from conftest import N, DATA, osoba
from popisky import opravy as O, spravci as SP, sprava as S, pm
from popisky.databaze import Databaze, nacti_soupisku
from test_88_audit_oprav import svet, Api, PROBLEMY, ocekavej  # noqa: F401  (fixture)
from test_26_spravci_opravy import _prepni, _sync

KLUB = "HC Vítkovice Ridera"
KODY = "V12\tSamuel Kňažko z Vítkovic\nV31\tbrankář Matous Babka z Vítkovic\nVT\ttrenér Milos Holan z Vítkovic"


def _cr():
    return pm.export_kodu([(KLUB, "V")], ulozit_zkratky=False).read_text(encoding="utf-8")


def test_opravy_u_kolegy(svet):
    g = svet
    api = Api()
    try:
        O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
        (N.SOUPISKY / f"{KLUB}.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
        pm.import_kodu(KODY, f"{KLUB}.txt")
        z = pm.nacti_zkratky(); z[KLUB] = "V"; pm.uloz_zkratky(z)
        osoba("Matous Babka", "Hokej", DATA / "obama.jpg")
        osoba("petr maly", "Ostatní", DATA / "biden.jpg")
        (N.SOUPISKY / "HC Test.csv").write_text("10;Jan Novak\n", encoding="utf-8")
        (N.SOUPISKY / "Česko U20.csv").write_text("5;Jan Novak\n", encoding="utf-8")
        osoba("Jan Novak", "Hokej", DATA / "obama2.jpg")
        (N.SOUPISKY / "Klub Smaz.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
        pm.import_kodu("K7\tKarel Smaz z Klubu\nKT\ttrenér Tomas Smaz z Klubu", "Klub Smaz.txt")
        _sync()
        _prepni("lukas", "eva"); _sync()
        ocekavej("V31\tbrankář Matous Babka z Vítkovic" in _cr(), f"(příprava) Eva nemá kódy PM: {_cr()}")
        _prepni("eva", "lukas"); _sync()

        # --- Lukáš (správce) opravuje v okně osoby
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Matous Babka",
                            "data": {"jmeno": "Matouš Bábka", "skupina": "Hokej", "klub": KLUB, "cislo": "31", "popis": "brankář"}})
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "petr maly", "data": {"jmeno": "Petr Maly", "skupina": "Ostatní"}})
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Samuel Kňažko",
                            "data": {"jmeno": "Samuel Kňažko", "skupina": "", "klub": KLUB, "cislo": "34"}})
        jn = Databaze().osoba("Jan Novak")                    # okno osoby posílá klub a číslo, které Databáze ukazuje
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Jan Novak",
                            "data": {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": jn.klub, "cislo": jn.cislo}})
        api("/api/sprava", {"op": "smaz_klub", "nazev": "Klub Smaz", "i_hrace": True})
        api.stop()

        def kontrola(kdo):
            db = Databaze()
            cr = _cr()
            ocekavej("Matous Babka" not in cr and "V31\tbrankář Matouš Bábka z Vítkovic" in cr, f"{kdo}: CR po opravě jména: {cr}")
            ocekavej("V34\tSamuel Kňažko" in cr and "V12\tSamuel" not in cr, f"{kdo}: CR po změně čísla 12→34: {cr}")
            o = db.osoba("Samuel Kňažko")
            ocekavej(o and o.cislo == "34" and o.kod == "V34", f"{kdo}: Samuel číslo/kód: {o and (o.cislo, o.kod)}")
            ocekavej([x.jmeno for x in db.osoby.values() if x.jmeno.casefold() == "petr maly"] == ["Petr Maly"],
                     f"{kdo}: oprava velkých písmen: {[x.jmeno for x in db.osoby.values() if x.jmeno.casefold() == 'petr maly']}")
            jn = [(k, c) for k in ("HC Test", "Česko U20") if (N.SOUPISKY / f"{k}.csv").exists()
                  for c, j, _p in nacti_soupisku(N.SOUPISKY / f"{k}.csv") if j == "Jan Novák"]
            # Známé omezení sdílení (ne chyba 2.8.4): kolega dostane hráče jen v jednom klubu – info.json nese jeden klub.
            # U mě (kdo == „Lukáš“) musí zůstat v obou soupiskách.
            ocekavej(len(jn) == 2 or kdo != "Lukáš", f"{kdo}: Jan Novák ve dvou soupiskách: {jn}")
            ocekavej(not any(x.klub == "Klub Smaz" for x in db.osoby.values()) and db.osoba("Tomas Smaz") is None,
                     f"{kdo}: smazaný klub s hráči: {[(x.jmeno, x.klub) for x in db.osoby.values() if 'Smaz' in x.jmeno or x.klub == 'Klub Smaz']}")

        kontrola("Lukáš")
        _sync()
        _prepni("lukas", "eva"); _sync()
        kontrola("Eva po synchronizaci")
        _sync()
        _prepni("eva", "lukas"); _sync()
        kontrola("Lukáš po synchronizaci s Evou")
    finally:
        api.stop()
    print("\n".join(["PROBLEMY:"] + PROBLEMY))
    assert not PROBLEMY, "\n" + "\n".join(PROBLEMY)
