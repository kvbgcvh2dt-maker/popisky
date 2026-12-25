"""Audit 8 Z – export pro Photo Mechanic: lidé přidaní v aplikaci do klubu z PM (hráč s číslem, lékař / trenér
bez čísla) mají v souborech Code replacements stejnou podobu jako spoluhráči a lidé s funkcí dostanou kód."""
from conftest import N
from popisky import kody as K, pm, sprava as S
from popisky.databaze import Databaze
from popisky.zpracovani import formatuj_jmeno


def _klub():
    K.import_kodu("V1\tbrankář Jan Novák z Vítkovic\tHC Vítkovice\nV2\tPetr Černý z Vítkovic\tHC Vítkovice\n"
                  "VT\ttrenér Karel Trnka z Vítkovic\tHC Vítkovice\n", "x.txt")
    S.nastav_sport_klubu("HC Vítkovice", "Hokej")


def _soubor_klubu():
    return (pm.CR_SLOZKA / "Kluby" / "HC Vítkovice – code replacements.txt").read_text(encoding="utf-8")


def test_hrac_pridany_v_aplikaci_ma_text_jako_spoluhraci():
    """Dřív „V5<TAB>Adam Nový“ vedle „V2<TAB>Petr Černý z Vítkovic“ – v popisku z PM i s formátem {pm}
    byl jeden hráč bez klubu."""
    _klub()
    S.uloz_osobu(None, {"jmeno": "Adam Nový", "skupina": "Hokej", "klub": "HC Vítkovice", "cislo": "5"})
    pm.obnov_cr()
    assert "V5\tAdam Nový z Vítkovic\tHC Vítkovice" in _soubor_klubu().splitlines()
    o = Databaze().najdi("Adam Nový") if hasattr(Databaze, "najdi") else Databaze().osoby["adam nový"]
    assert formatuj_jmeno("{pm}", o, o.jmeno, "cs") == "Adam Nový z Vítkovic"


def test_lekar_bez_cisla_pridany_v_aplikaci_je_v_souboru_pro_pm():
    """Člověk bez čísla s funkcí přidaný v okně osoby neměl kód – v souborech pro PM chyběl úplně."""
    _klub()
    S.uloz_osobu(None, {"jmeno": "Ivo Mráz", "skupina": "Hokej", "klub": "HC Vítkovice", "cislo": "", "popis": "lékař"})
    S.uloz_osobu(None, {"jmeno": "Jan Tichý", "skupina": "Hokej", "klub": "HC Vítkovice", "cislo": "", "popis": "trenér"})
    pm.obnov_cr()
    radky = _soubor_klubu().splitlines()
    assert "VL\tlékař Ivo Mráz z Vítkovic\tHC Vítkovice" in radky
    assert "VTT\ttrenér Jan Tichý z Vítkovic\tHC Vítkovice" in radky          # VT už má Karel Trnka
    kody = [r.split("\t")[0] for r in radky if "\t" in r]
    assert len(kody) == len(set(kody))
    # změna zkratky klubu se propíše i do nových kódů
    z = pm.nacti_zkratky(); z["HC Vítkovice"] = "VI"; pm.uloz_zkratky(z)
    pm.obnov_cr()
    assert "VIL\tlékař Ivo Mráz z Vítkovic\tHC Vítkovice" in _soubor_klubu().splitlines()


def test_funkce_v_jazyce_popisku(monkeypatch):
    """Funkce člověka bez čísla se do kódů bere v jazyce popisků (dřív jen česká – anglický „coach“ chyběl)."""
    _klub()
    N.nastav_hodnotu("JAZYK_POPISKU", "en")
    S.uloz_osobu(None, {"jmeno": "John Smith", "skupina": "Hokej", "klub": "HC Vítkovice", "cislo": "", "popis": "doctor"})
    zaz = K.nacti()["HC Vítkovice"]["osoby"]
    assert [o["post"] for o in zaz if o["jmeno"] == "John Smith"] == ["doctor"]
