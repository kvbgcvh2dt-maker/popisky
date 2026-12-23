"""Audit B (23. 12. 2026): staré přestupy a staré opravy čísel dresů se při KAŽDÉ synchronizaci provedou znovu
(PR.proved_vse, O.znovu_strukturu) – a přepíšou novější soupisku, kterou fotograf mezitím naimportoval
z Code replacements / zápisu o utkání. Import soupisky žádný přestup ani opravu nezapisuje."""
from conftest import N
from popisky import prestupy as PR, opravy as O, sprava as S
from popisky.pm import import_kodu
from popisky.databaze import Databaze, nacti_soupisku


def _sp(klub):
    return {j: c for c, j, _p in nacti_soupisku(N.SOUPISKY / f"{klub}.csv")}


def test_stary_prestup_nesmaze_hrace_z_nove_importovane_soupisky():
    """Říjen: Petr Hráč přestoupil z HC A do HC B (záznam přestupu). Prosinec: fotograf naimportuje nové CR
    klubu HC A, kde Petr zase je (návrat z hostování). Po synchronizaci (proved_vse) z HC A zmizí."""
    (N.SOUPISKY / "HC A.csv").write_text("cislo;jmeno;post\n9;Petr Hrac;\n1;Adam A;\n", encoding="utf-8")
    (N.SOUPISKY / "HC B.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
    s = PR._stav()
    s.setdefault("prestupy", {})["0123456789abcdef"] = {
        "id": "0123456789abcdef", "jmeno": "Petr Hrac", "z": "HC A", "do": "HC B", "cislo": "9", "sport": "",
        "kdo": "Lukáš Kaboň", "kdy": "2026-10-01T10:00:00"}
    PR._uloz(s)
    PR.proved_vse()
    assert "Petr Hrac" in _sp("HC B") and "Petr Hrac" not in _sp("HC A")
    # nová soupiska HC A z Photo Mechanicu (Petr je zpět); z HC B ho fotograf ručně odebral
    S.uloz_osobu("Petr Hrac", {"klub": ""}, cast=["klub"])        # (tohle zapíše nový přestup B → –)
    import_kodu("A9\tPetr Hrac z Áčka\nA1\tAdam A z Áčka", "HC A.txt")
    assert "Petr Hrac" in _sp("HC A")
    PR.proved_vse()                                               # každá synchronizace
    assert "Petr Hrac" in _sp("HC A"), f"hráč zmizel z nově importované soupisky: {_sp('HC A')}"
    o = Databaze().osoba("Petr Hrac")
    assert o.klub == "HC A" and o.kod == "A9", (o.klub, o.kod)


def test_stary_prestup_a_import_bez_rucniho_odebrani():
    """Stejné, ale bez ruční úpravy: import nového CR klubu HC A → při synchronizaci hráč z HC A zmizí
    (i z kódů PM, takže z CR souboru HC A)."""
    (N.SOUPISKY / "HC A.csv").write_text("cislo;jmeno;post\n9;Petr Hrac;\n", encoding="utf-8")
    (N.SOUPISKY / "HC B.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
    s = PR._stav()
    s.setdefault("prestupy", {})["0123456789abcdef"] = {
        "id": "0123456789abcdef", "jmeno": "Petr Hrac", "z": "HC A", "do": "HC B", "cislo": "9", "sport": "",
        "kdo": "Lukáš Kaboň", "kdy": "2026-10-01T10:00:00"}
    PR._uloz(s)
    PR.proved_vse()
    r = import_kodu("A9\tPetr Hrac z Áčka", "HC A.txt")
    PR.proved_vse()
    # 2.8.4 (review R): hráč, který z HC A přestoupil a v HC B pořád je, se souborem z PM nevrátí
    # (starý soubor by ho nechal ve dvou klubech) – import ho ohlásí, zpět ho vrátí tlačítko Přestup…
    assert "Petr Hrac" in _sp("HC B") and "Petr Hrac" not in _sp("HC A"), (_sp("HC A"), _sp("HC B"))
    assert r[0]["prestoupili"] == ["Petr Hrac"], r


def test_stara_oprava_cisla_neprepise_novou_soupisku():
    """Říjen: správce změnil Petrovi číslo na 34 (oprava „dres“). Prosinec: nová sezóna, import CR, Petr má 12.
    Po synchronizaci s kolegou (znovu_strukturu) má Petr zase 34 – a import se tváří, že neproběhl."""
    (N.SOUPISKY / "HC A.csv").write_text("cislo;jmeno;post\n34;Petr Hrac;\n", encoding="utf-8")
    s = O._stav()
    s.setdefault("opravy", {})["fedcba9876543210"] = {
        "id": "fedcba9876543210", "typ": "dres", "data": {"klub": "HC A", "hraci": [["Petr Hrac", "34"]]},
        "kdo": "Lukáš Kaboň", "kdy": "2026-10-01T10:00:00"}
    O._uloz(s)
    import_kodu("A12\tPetr Hrac z Áčka", "HC A.txt")
    assert _sp("HC A").get("Petr Hrac") == "12", _sp("HC A")
    O.znovu_strukturu()                                           # po každém stažení dat kolegy
    assert _sp("HC A").get("Petr Hrac") == "12", f"stará oprava přepsala nové číslo: {_sp('HC A')}"
