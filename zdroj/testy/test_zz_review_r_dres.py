"""Review R (2.8.4): oprava „dres“ od kolegy – prohození čísel dvou hráčů v jedné opravě."""
from conftest import N
from popisky import opravy as O, sprava as S


def _soup(klub, radky):
    (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno;post\n" + "".join(f"{c};{j};\n" for c, j in radky),
                                            encoding="utf-8")


def test_prohozeni_cisel_v_jedne_oprave_se_provede():
    """Kolega v Soupisce ze zápisu (nebo hromadně) opravil prohozená čísla: Novák 12→15, Starý 15→12.
    zaznamenej_dresy z toho udělá JEDNU opravu se dvěma hráči. 2.8.4 přeskočí číslo, „které už má jiný hráč“
    – u prohození tedy oba řádky a oprava se neprovede vůbec."""
    _soup("HC Domácí", [("12", "Jan Novák"), ("15", "Petr Starý")])
    O._proved_strukturu("dres", {"klub": "HC Domácí", "hraci": [["Jan Novák", "15"], ["Petr Starý", "12"]],
                                 "_kdy": "2026-12-23T10:00:00"})
    cisla = {j: c for c, j, _p in S._cti_soupisku("HC Domácí")}
    assert cisla == {"Jan Novák": "15", "Petr Starý": "12"}, cisla


def test_stary_soubor_cr_po_prestupu_hrac_neni_ve_dvou_klubech():
    """Kolega dal Jana Nováka z HC Domácí do HC Hosté (přestup přišel a provedl se). Fotograf pak naimportuje
    svůj STARÝ soubor kódů HC Domácí z PM, kde Jan ještě je. import_kodu ho vrátí do HC Domácí a označí
    jako „moji změnu“ → přestup už neplatí a Jan zůstane v obou klubech (oba kódy v CR)."""
    from popisky import prestupy as PR, synchronizace as Y
    from popisky.kody import import_kodu
    _soup("HC Domácí", [("10", "Petr Starý")])
    _soup("HC Hosté", [("17", "Jan Novák")])
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["prestupy"] = {"aaaabbbbccccdddd": {"id": "aaaabbbbccccdddd", "jmeno": "Jan Novák", "z": "HC Domácí",
                                              "do": "HC Hosté", "cislo": "17", "sport": "", "kdo": "Petr",
                                              "kdy": "2026-12-01T10:00:00", "prijato": "2026-12-01T10:05:00"}}
        Y._uloz_stav(s)
    import_kodu("D49\tJan Novák z Domácích\tHC Domácí\nD10\tPetr Starý z Domácích\tHC Domácí", "kody.txt")
    PR.proved_vse()
    kluby = [kl for kl in ("HC Domácí", "HC Hosté") if any(j == "Jan Novák" for _c, j, _p in S._cti_soupisku(kl))]
    assert len(kluby) == 1, f"Jan Novák je v soupiskách {kluby}"


def test_stary_prestup_po_aktualizaci_neprepise_pozdejsi_cislo():
    """Data z 2.8.3: přestup Jana do HC Hosté s číslem 17 (listopad), Jan pak v HC Hosté dostal číslo 23
    (okno osoby ve 2.8.3 – žádná značka .mistni_zmeny.json). 2.8.4 nemá „prestupy_provedene“ ze staré verze,
    takže první synchronizace po aktualizaci vrátí Janovi číslo 17 z přestupu."""
    from popisky import prestupy as PR, synchronizace as Y
    _soup("HC Domácí", [("10", "Petr Starý")])
    _soup("HC Hosté", [("23", "Jan Novák")])
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["prestupy"] = {"aaaabbbbccccdddd": {"id": "aaaabbbbccccdddd", "jmeno": "Jan Novák", "z": "HC Domácí",
                                              "do": "HC Hosté", "cislo": "17", "sport": "", "kdo": "Petr",
                                              "kdy": "2026-11-01T10:00:00", "prijato": "2026-11-01T10:05:00"}}
        Y._uloz_stav(s)
    PR.proved_vse()
    cisla = {j: c for c, j, _p in S._cti_soupisku("HC Hosté")}
    assert cisla["Jan Novák"] == "23", f"starý přestup přepsal číslo: {cisla}"
