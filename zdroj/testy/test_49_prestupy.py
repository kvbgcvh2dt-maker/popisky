"""1.8.15: přestup hráče mezi kluby – kód z Photo Mechanicu se změní a přestup se rozešle všem kolegům."""
import pytest
from conftest import N
from popisky import synchronizace as Y, sprava as S, prestupy as PR
from popisky.databaze import Databaze
from popisky.pm import nacti_zkratky, uloz_zkratky
from test_19_synchronizace import gh, dva, _prepni, _osoby, SKLAD  # noqa: F401  (přípravky falešného GitHubu)


def _hrac():
    o = Databaze().osoby.get(N.normalizuj("Jan Novák"))
    return o


def test_prestup_zmeni_kod_photo_mechanicu():
    from popisky.kody import import_kodu
    import_kodu("V49\tútočník Jan Novák z Domácích\tHC Domácí\nV10\tPetr Starý z Domácích\tHC Domácí", "kody.txt")
    S.vytvor_klub("HC Hosté")
    z = nacti_zkratky(); z["HC Hosté"] = "H"; uloz_zkratky(z)
    o = _hrac()
    assert o.klub == "HC Domácí" and o.kod == "V49" and "Domácích" in o.pm
    S.uloz_osobu("Jan Novák", {"jmeno": "Jan Novák", "klub": "HC Hosté", "cislo": ""}, cast=["klub", "cislo"])
    o = _hrac()
    assert o.klub == "HC Hosté" and o.cislo == "49" and o.kod == "H49" and "Domácích" not in (o.pm or "")
    assert all(j != "Jan Novák" for _c, j, _p in S._cti_soupisku("HC Domácí"))
    assert not PR._stav().get("prestupy")                    # bez sdílení se nic nezaznamenává


def test_cislo_obsazene_v_novem_klubu_hrac_bez_cisla():
    S.vytvor_klub("HC Domácí"); S.vytvor_klub("HC Hosté")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Karel Rychlý", "skupina": "Hokej", "klub": "HC Hosté", "cislo": "17"})
    PR.presun("Jan Novák", "HC Hosté")
    o = _hrac()
    assert o.klub == "HC Hosté" and not o.cislo                 # sedmnáctku má Karel – Jan bez čísla
    PR.presun("Jan Novák", "")
    assert not _hrac().klub


def test_prestup_se_rozesle_kolegovi_a_vydrzi(dva):
    hl = []
    Y.synchronizovat(hl.append)                               # Lukáš nahraje
    _prepni("lukas", "petr")
    Y.synchronizovat(hl.append)                               # Petr (má Jana v HC Vítkovice Ridera) nahraje
    _prepni("petr", "lukas")
    Y.synchronizovat(hl.append)                               # Lukáš dostane Jana
    assert _osoby()["Jan Novák"]["klub"] == "HC Vítkovice Ridera"
    # Lukáš udělá přestup do nového klubu (Petr ho ještě nemá)
    S.vytvor_klub("HC Hosté", "Hokej")
    S.uloz_osobu("Jan Novák", {"jmeno": "Jan Novák", "klub": "HC Hosté", "cislo": "17"}, cast=["klub", "cislo"])
    assert len(PR._stav()["prestupy"]) == 1
    Y.synchronizovat(hl.append)
    assert any(c.startswith("prestupy/") for c in dva.soubory())
    _prepni("lukas", "petr")
    hl.clear()
    Y.synchronizovat(hl.append)                               # Petr: přestup se provede, klub se založí i se sportem
    assert _osoby()["Jan Novák"]["klub"] == "HC Hosté" and _osoby()["Jan Novák"]["cislo"] == "17"
    assert any("Přestup od Lukáš Kaboň" in h for h in hl)
    from popisky import sporty as SP
    assert SP.sport_klubu("HC Hosté")[0] == "Hokej"
    assert all(j != "Jan Novák" for _c, j, _p in S._cti_soupisku("HC Vítkovice Ridera"))
    Y.synchronizovat(hl.append)                               # Petr nahraje nový stav
    _prepni("petr", "lukas")
    Y.synchronizovat(hl.append)                               # data od Petra už Jana do starého klubu nevrátí
    assert _osoby()["Jan Novák"]["klub"] == "HC Hosté"
    assert all(j != "Jan Novák" for _c, j, _p in S._cti_soupisku("HC Vítkovice Ridera"))


def test_stary_stav_kolegy_hrace_nevrati(dva):
    """Kolega, který přestup ještě nemá, pošle Jana ve starém klubu – po sloučení platí přestup."""
    hl = []
    _prepni("lukas", "petr")
    Y.synchronizovat(hl.append)                               # Petr nahraje Jana ve starém klubu
    _prepni("petr", "lukas")
    Y.synchronizovat(hl.append)                               # Lukáš stáhne Petra: Jan je v Ridera
    PR.prijmi([{"id": "a1b2c3d4e5f60718", "jmeno": "Jan Novák", "z": "HC Vítkovice Ridera", "do": "HC Hosté",
                "cislo": "", "sport": "Hokej", "kdo": "Eva", "kdy": "2026-12-20T09:00:00"}])
    Y.synchronizovat(hl.append)                               # přestup od Evy se provede
    assert _osoby()["Jan Novák"]["klub"] == "HC Hosté" and _osoby()["Jan Novák"]["cislo"] == "17"
    # novější přestup vyhrává
    PR.prijmi([{"id": "b1b2c3d4e5f60718", "jmeno": "Jan Novák", "z": "HC Hosté", "do": "HC Vítkovice Ridera",
                "cislo": "", "kdo": "Eva", "kdy": "2026-12-20T10:00:00"}])
    PR.proved_vse()
    assert _osoby()["Jan Novák"]["klub"] == "HC Vítkovice Ridera"
    # správce vidí nové přestupy a může je vrátit
    p = PR.prehled()
    assert p["nove"] == 2 and p["prestupy"][0]["kdo"] == "Eva"
    PR.vrat(p["prestupy"][0]["id"])
    assert _osoby()["Jan Novák"]["klub"] == "HC Hosté"
    PR.beru_na_vedomi()
    assert PR.prehled()["nove"] == 0


def test_neplatne_zaznamy_se_zahodi():
    assert PR.prijmi([{"id": "../../x", "jmeno": "A", "z": "B", "do": "C", "kdy": "2026"},
                      {"id": "abcdef12", "jmeno": "", "z": "B", "do": "C", "kdy": "2026"},
                      {"id": "abcdef13", "jmeno": "A", "z": "", "do": "", "kdy": "2026"},
                      "nesmysl"]) == 0
