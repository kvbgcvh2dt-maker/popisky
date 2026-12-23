"""Audit B (23. 12. 2026): přejmenování, čísla dresů, sloučení a mazání vs. kódy z Photo Mechanicu (.kody.json)
a soubory Code replacements (CR). Testy, které na 2.8.3 selhávají, dokazují chybu."""
import json
import shutil
from conftest import N, DATA, osoba
from popisky import sprava as S, kody as K
from popisky.databaze import Databaze, nacti_soupisku

KLUB = "HC Vítkovice Ridera"
KODY = "\n".join([
    "V12\tSamuel Kňažko z Vítkovic",
    "V31\tbrankář Matous Babka z Vítkovic",
    "V89\tJan Šír z Vítkovic",
    "VT\ttrenér Milos Holan z Vítkovic",
])


def _priprav():
    from popisky.pm import import_kodu, uloz_zkratky, nacti_zkratky
    (N.SOUPISKY / f"{KLUB}.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
    import_kodu(KODY, f"{KLUB}.txt")
    z = nacti_zkratky(); z[KLUB] = "V"; uloz_zkratky(z)


def _cr():
    from popisky.pm import export_kodu
    return export_kodu([(KLUB, "V")], ulozit_zkratky=False).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1. přejmenování (oprava diakritiky)
def test_prejmenovani_hrace_z_pm_opravi_i_text_pro_cr_a_pm():
    """Hráč z importu CR „brankář Matous Babka z Vítkovic“ → oprava jména na „Matouš Bábka“.
    Soubor Code replacements pro PM i formát {pm} musí mít NOVÉ jméno, jinak PM dál píše „Matous Babka“."""
    _priprav()
    assert "V31\tbrankář Matous Babka z Vítkovic" in _cr()
    S.uloz_osobu("Matous Babka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])     # stejně jako oprava od správce
    cr = _cr()
    assert "Matous Babka" not in cr, cr
    assert "V31\tbrankář Matouš Bábka z Vítkovic" in cr, cr
    from popisky.zpracovani import formatuj_jmeno
    o = Databaze().osoba("Matouš Bábka")
    assert formatuj_jmeno("{pm}", o, o.jmeno, "cs") == "brankář Matouš Bábka z Vítkovic"


def test_prejmenovani_trenera_bez_cisla_opravi_cr():
    _priprav()
    S.uloz_osobu("Milos Holan", {"jmeno": "Miloš Holaň"}, cast=["jmeno"])
    cr = _cr()
    assert "VT\ttrenér Miloš Holaň z Vítkovic" in cr, cr


# ---------------------------------------------------------------- číslo dresu vs. kód z PM
def test_zmena_cisla_hrace_z_pm_se_projevi_v_cr_a_kodu():
    """Hráč V12 z importu CR dostane nové číslo 34 (Upravit osobu / 34_Jméno.jpg). Soupiska má 34,
    ale CR soubor i kód v popisku musí mít V34 – ne staré V12."""
    _priprav()
    S.uloz_osobu("Samuel Kňažko", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    assert ("34", "Samuel Kňažko", "") in nacti_soupisku(N.SOUPISKY / f"{KLUB}.csv")
    o = Databaze().osoba("Samuel Kňažko")
    assert o.cislo == "34"
    assert o.kod == "V34", o.kod
    cr = _cr()
    assert "V34\tSamuel Kňažko z Vítkovic" in cr, cr
    assert "V12\tSamuel Kňažko" not in cr, cr


def test_cislo_z_nazvu_fotky_u_hrace_z_pm():
    """Import 34_Samuel_Knazko.jpg (cisla_z_importu) – stejný problém přes cestu „Přidat fotky podle názvů“."""
    _priprav()
    zm, ch = S.cisla_z_importu([{"jmeno": "Samuel Kňažko", "cislo": "34"}])
    assert zm == ["Samuel Kňažko"] and not ch
    assert "V34\tSamuel Kňažko" in _cr() and "V12\t" not in _cr(), _cr()


def test_uvolnene_cislo_patri_novemu_hraci():
    """Samuel 12 → 34, pak Jan Šír dostane uvolněnou 12. =V12= v PM musí být Jan Šír, ne Samuel."""
    _priprav()
    S.uloz_osobu("Samuel Kňažko", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    S.uloz_osobu("Jan Šír", {"klub": KLUB, "cislo": "12"}, cast=("klub", "cislo"))
    radky = [r for r in _cr().splitlines() if r.startswith("V12\t")]
    assert len(radky) == 1 and "Jan Šír" in radky[0], _cr()
    assert Databaze().osoba("Jan Šír").kod == "V12"


# ---------------------------------------------------------------- 3. sloučení duplicit z importu
def test_slouceni_do_trenera_bez_cisla():
    """Import fotek založil „Milos Holan“ (složka s fotkou), v kódech PM je trenér „Milos Holan“ jinak napsaný
    „Miloš Holaň“ (po opravě). Sloučit složku do trenéra (bez čísla, jen v .kody.json) musí jít."""
    _priprav()
    S.uloz_osobu("Milos Holan", {"jmeno": "Miloš Holaň"}, cast=["jmeno"])
    osoba("Milos Holan", "Hokej", DATA / "obama.jpg")                      # duplicita z importu fotek
    assert S.slouc_osoby("Milos Holan", "Miloš Holaň") == "Miloš Holaň"
    db = Databaze()
    assert "milos holan" not in db.osoby
    o = db.osoba("Miloš Holaň")
    assert len(o.reference) == 1 and o.klub == KLUB and o.kod == "VT"


def test_slouceni_hrace_z_kodu_do_duplicity_nevrati_duplicitu():
    """Duplicita „Jan Sir“ (složka z importu, bez klubu) a „Jan Šír“ (V89 z PM). Uživatel sloučí opačným směrem
    (Jan Šír → Jan Sir). Zdroj nesmí v databázi zůstat (kódy ho nesmí vzkřísit) a cíl převezme klub, číslo i kód."""
    _priprav()
    osoba("Jan Sir", "Hokej", DATA / "obama.jpg")
    S.slouc_osoby("Jan Šír", "Jan Sir")
    db = Databaze()
    assert "jan šír" not in db.osoby, "sloučená osoba je v databázi dál (z .kody.json)"
    o = db.osoba("Jan Sir")
    assert o.klub == KLUB and o.cislo == "89" and o.kod == "V89", (o.klub, o.cislo, o.kod)
    assert "Jan Šír" not in _cr()


# ---------------------------------------------------------------- 4. smazání klubu / skupiny
def test_smazani_klubu_bez_hracu_neprida_duchy():
    """Smazání klubu (hráči zůstanou): nikdo nesmí dál patřit ke smazanému klubu (kódy PM, zkratka)."""
    _priprav()
    S.smaz_klub(KLUB, i_hrace=False)
    db = Databaze()
    assert all(o.klub != KLUB for o in db.osoby.values()), \
        {o.jmeno: o.klub for o in db.osoby.values() if o.klub == KLUB}


def test_smazani_klubu_i_s_hraci_smaze_i_trenery():
    _priprav()
    S.smaz_klub(KLUB, i_hrace=True)
    db = Databaze()
    assert not db.osoby, sorted(db.osoby)


def test_smazani_skupiny_smaze_lidi_i_z_kodu():
    _priprav()
    osoba("Milos Holan", "Trenéři", DATA / "obama.jpg")
    S.smaz_skupinu("Trenéři")
    assert Databaze().osoba("Milos Holan") is None


# ---------------------------------------------------------------- sloučení klubů s kódy z PM
def test_slouceni_klubu_obsazene_cislo_neni_v_cr_dvakrat():
    """Klub B (z importu CR, B12 Beda Bílý) se sloučí do klubu A, kde č. 12 má Adam. Beda zůstane bez čísla –
    v CR klubu A ale nesmí být dva různí lidé pod kódem A12."""
    from popisky.pm import import_kodu, uloz_zkratky, nacti_zkratky, export_kodu
    (N.SOUPISKY / "HC A.csv").write_text("cislo;jmeno;post\n12;Adam Prvni;\n", encoding="utf-8")
    (N.SOUPISKY / "HC B.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
    import_kodu("B12\tBeda Bily z Béčka\nB7\tCyril Treti z Béčka", "HC B.txt")
    z = nacti_zkratky(); z.update({"HC A": "A", "HC B": "B"}); uloz_zkratky(z)
    S.sluc_kluby("HC B", "HC A")
    cr = export_kodu([("HC A", "A")], ulozit_zkratky=False).read_text(encoding="utf-8")
    a12 = [r for r in cr.splitlines() if r.startswith("A12\t")]
    assert len(a12) == 1 and "Adam Prvni" in a12[0], cr
    o = Databaze().osoba("Beda Bily")
    assert o.klub == "HC A" and not o.cislo and o.kod != "A12", (o.klub, o.cislo, o.kod)


# ---------------------------------------------------------------- opakovaný import CR (7. idempotence)
def test_opakovany_import_cr_nevyhodi_lidi_bez_cisla():
    """Klub z CR; fotograf pak přidá hráče bez čísla (import fotek podle názvů) a trenéra v okně osoby.
    Opakovaný import TÉHOŽ CR souboru je nesmí vyřadit z klubu (kódy klubu se přepíšou celé)."""
    _priprav()
    zal, ch = S.zaloz_z_importu([{"jmeno": "Jan Bez", "klub": KLUB}])
    assert zal == ["Jan Bez"], ch
    S.uloz_osobu(None, {"jmeno": "Karel Masér", "skupina": "Hokej", "klub": KLUB, "popis": "masér"})
    assert Databaze().osoba("Jan Bez").klub == KLUB and Databaze().osoba("Karel Masér").klub == KLUB
    from popisky.pm import import_kodu
    import_kodu(KODY, f"{KLUB}.txt")                                 # stejný soubor znovu
    db = Databaze()
    assert db.osoba("Jan Bez").klub == KLUB, "hráč bez čísla po opakovaném importu CR vypadl z klubu"
    assert db.osoba("Karel Masér").klub == KLUB, "trenér/masér po opakovaném importu CR vypadl z klubu"
    assert len(db.osoby) == 6


def test_opakovany_import_cr_po_oprave_jmena_nezalozi_duplicitu():
    """Fotograf opraví v aplikaci „Matous Babka“ → „Matouš Bábka“, pak znovu naimportuje původní CR z PM
    (jméno bez diakritiky). Vznikne zase „Matous Babka“ vedle „Matouš Bábka“ – dva lidé s č. 31?"""
    _priprav()
    osoba("Matous Babka", "Hokej", DATA / "obama.jpg")
    S.uloz_osobu("Matous Babka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])
    from popisky.pm import import_kodu
    import_kodu(KODY, f"{KLUB}.txt")
    db = Databaze()
    babka = sorted((o.jmeno, o.klub, o.cislo, len(o.reference)) for o in db.osoby.values() if K.klic_nazvu(o.jmeno) == "matousbabka")
    assert len(babka) == 1, f"po opakovaném importu jsou dva: {babka}"
