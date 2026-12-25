"""Audit 8 R: zápis souborů pro PM (export/Code replacements) není změna dat pro synchronizaci.
Synchronizace sama plánuje obnov_cr_pozdeji(2.0) hned po stažení oprav a během stahování dat kolegů (sekundy)
časovač proběhne. Audit 2 B: synchronizace nahraný otisk posune jen, když se ZMENY_DB mezitím nezměnilo;
audit 6 S: obnov_cr počítal každé přepsání CR jako změnu → po KAŽDÉ synchronizaci s daty kolegů se moje data
nahrávala znovu (přesně to, čemu měl otisk zabránit). Skutečná změna kódů (srovnej → kody.uloz) se počítá dál."""
from conftest import N
from popisky import pm, kody, synchronizace as SY


def _klub():
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno;post\n10;Jan Novák;\n", encoding="utf-8")
    z = pm.nacti_zkratky(); z["HC Domácí"] = "V"; pm.uloz_zkratky(z)


def test_obnov_cr_bez_zmeny_dat_neni_zmena_pro_sync():
    _klub()
    pm.obnov_cr()                                   # první srovnání kódů (to je skutečná změna)
    for f in pm.CR_SLOZKA.rglob("*.txt"):
        f.unlink()
    n = N.ZMENY_DB["n"]
    pm.obnov_cr()
    assert list(pm.CR_SLOZKA.rglob("*.txt")), "CR se mají zapsat"
    assert N.ZMENY_DB["n"] == n, "přepsání souborů pro PM se počítalo jako změna databáze"
    # CR nejsou mezi daty, která synchronizace nahrává
    assert not any("Code replacements" in x for x in SY._soubory_db())


def test_skutecna_zmena_kodu_se_pocita():
    _klub()
    kody.import_kodu("v10\tJan Novák\n", "HC Domácí")
    pm.obnov_cr()
    (N.SOUPISKY / "HC Domácí.csv").write_text("cislo;jmeno;post\n11;Jan Novák;\n", encoding="utf-8")   # mimo program
    n = N.ZMENY_DB["n"]
    pm.obnov_cr()                                   # srovnej přepíše kódy (V10 → V11) = změna
    assert N.ZMENY_DB["n"] > n
    assert "V11" in (pm.CR_SLOZKA / "Kluby" / "HC Domácí – code replacements.txt").read_text(encoding="utf-8")
