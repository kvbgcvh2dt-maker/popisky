"""Audit C (2.8.2/2.8.3): okrajové případy importu fotek podle názvů, čísel z názvů a exportu fotek tváří – logika přímo přes sprava."""
import shutil, time, unicodedata
from pathlib import Path
import cv2
import numpy as np
from conftest import N, DATA, osoba
from popisky import sprava as S
from popisky.databaze import Databaze, nacti_soupisku


def _soupiska(klub="HC Test"):
    return {j: c for c, j, _p in nacti_soupisku(N.SOUPISKY / f"{klub}.csv")}


def _kody_pm():
    from popisky.pm import import_kodu
    import_kodu("T12\tPetr Starý z Testu\nT1\tViktor Budínský z Testu\nTT\ttrenér Jan Trenér z Testu\n", "HC Test.txt")


def _cr(klub="HC Test"):
    from popisky.pm import export_kodu, nacti_zkratky
    return Path(export_kodu([(klub, nacti_zkratky().get(klub, "T"))])).read_text(encoding="utf-8")


# ---------------------------------------------------------------- čísla z názvů × kódy z Photo Mechanicu (CR)
def test_hrac_z_kodu_pm_bez_cisla_dostane_cislo_i_v_cr():
    """Člověk z kódů PM bez čísla (TT) dostane z 34_Jan_Trener.jpg číslo 34 → v CR musí být T34."""
    _kody_pm()
    assert Databaze().osoba("Jan Trenér").kod == "TT"
    zm, ch = S.cisla_z_importu([{"jmeno": "Jan Trenér", "cislo": "34"}])
    assert zm == ["Jan Trenér"] and not ch
    assert _soupiska()["Jan Trenér"] == "34"
    cr = _cr()
    assert "T34\t" in cr, cr                               # číslo z importu se do Photo Mechanicu nedostane
    assert Databaze().osoba("Jan Trenér").kod == "T34"


def test_hrac_z_kodu_pm_zmena_cisla_v_cr():
    """Hráč z kódů PM (T12) dostane z 7_Petr_Stary.jpg číslo 7 → CR musí mít T7, ne staré T12."""
    _kody_pm()
    zm, ch = S.cisla_z_importu([{"jmeno": "Petr Starý", "cislo": "7"}])
    assert zm == ["Petr Starý"] and not ch and _soupiska()["Petr Starý"] == "7"
    cr = _cr()
    assert "T7\t" in cr and "T12\t" not in cr, cr          # v CR zůstane staré číslo T12
    assert Databaze().osoba("Petr Starý").kod == "T7"


# ---------------------------------------------------------------- založení z importu
def test_dve_fotky_tehoz_noveho_hrace_v_jedne_davce():
    """viktor_novy.jpg + viktor_novy_2.jpg → UI pošle dvakrát totéž jméno; má vzniknout 1 hráč bez chybové hlášky."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n1;Jan Prvni;\n", encoding="utf-8")
    zal, ch = S.zaloz_z_importu([{"jmeno": "Viktor Novy", "klub": "HC Test", "cislo": ""},
                                 {"jmeno": "Viktor Novy", "klub": "HC Test", "cislo": ""}])
    assert zal.count("Viktor Novy") >= 1
    assert sum(1 for o in Databaze().osoby.values() if o.jmeno == "Viktor Novy") == 1
    assert not ch, ch                                      # UI pak hlásí „1 se nepodařilo“, i když je všechno v pořádku


def test_stejne_cislo_dvakrat_v_davce_uzivatel_se_dozvi():
    """34_jan_a.jpg + 34_petr_b.jpg: druhý dostane tiše bez čísla – v okně měl „č. 34“, hláška nic neřekne."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n1;Jan Prvni;\n", encoding="utf-8")
    zal, ch = S.zaloz_z_importu([{"jmeno": "Jan Aaa", "klub": "HC Test", "cislo": "34"},
                                 {"jmeno": "Petr Bbb", "klub": "HC Test", "cislo": "34"}])
    assert zal == ["Jan Aaa", "Petr Bbb"]
    assert _soupiska()["Jan Aaa"] == "34" and "Petr Bbb" not in _soupiska()
    assert ch, "vynechané číslo dresu se uživateli neoznámí"


def test_cisla_0_007_100():
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n1;Jan Prvni;\n", encoding="utf-8")
    zal, ch = S.zaloz_z_importu([{"jmeno": "Nula Hrac", "klub": "HC Test", "cislo": "0"},
                                 {"jmeno": "Sedm Hrac", "klub": "HC Test", "cislo": "007"},
                                 {"jmeno": "Sto Hrac", "klub": "HC Test", "cislo": "100"}])
    assert not ch, ch
    s = _soupiska()
    assert (s["Nula Hrac"], s["Sedm Hrac"], s["Sto Hrac"]) == ("0", "7", "100"), s
    cr = _cr()
    assert "T0\tNula Hrac" in cr and "T7\tSedm Hrac" in cr and "T100\tSto Hrac" in cr, cr


def test_nfd_jmeno_z_macu_se_ulozi_slozene():
    """macOS posílá názvy souborů rozložené (NFD). Jméno nového hráče se musí uložit v NFC,
    jinak vznikne podruhé (z PM / soupisky v NFC) a v popisku budou rozložené znaky."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n1;Jan Prvni;\n", encoding="utf-8")
    nfd = unicodedata.normalize("NFD", "Vít Škrkoň")
    zal, ch = S.zaloz_z_importu([{"jmeno": nfd, "klub": "HC Test", "cislo": "9"}])
    assert zal and not ch
    assert unicodedata.is_normalized("NFC", zal[0]), ascii(zal[0])
    assert unicodedata.is_normalized("NFC", next(iter(_soupiska()))) or all(unicodedata.is_normalized("NFC", j) for j in _soupiska())
    # tentýž člověk zapsaný normálně (NFC) – např. ze soupisky od kolegy – nesmí vzniknout podruhé
    zal2, ch2 = S.zaloz_z_importu([{"jmeno": "Vít Škrkoň", "klub": "HC Test", "cislo": ""}])
    assert not zal2, "Vít Škrkoň je v databázi dvakrát (NFD a NFC)"


def test_hrac_bez_tymu_s_cislem():
    """Tým „bez týmu“ + 34_Jan_Novak.jpg: číslo se zahodí bez upozornění (nemá kam). Aspoň ať se neztratí potichu."""
    zal, ch = S.zaloz_z_importu([{"jmeno": "Jan Volny", "klub": "", "cislo": "34"}])
    assert zal == ["Jan Volny"]
    o = Databaze().osoba("Jan Volny")
    assert o and not o.klub
    assert ch, "číslo 34 se bez týmu tiše zahodilo"


# ---------------------------------------------------------------- import fotky: poškozený soubor, výkon, falešná shoda
def test_poskozeny_soubor_se_neulozi(tmp_path):
    osoba("Jan Novák", "Hokej")
    with __import__("pytest").raises(S.Chyba):
        S.importuj_fotku("Jan Novák", "jan_novak.jpg", b"\xff\xd8\xff\xe0 to neni fotka" * 10, "Hokej")
    assert S.fotky_osoby("Jan Novák") == [], "poškozený soubor se uložil jako fotka tváře"


def test_dve_ruzne_fotky_tehoz_cloveka_se_pridaji():
    """Jiné fotky téhož člověka (jiné focení) se nesmí vyhodnotit jako stejné."""
    osoba("Barack Obama", "Politici")
    S.importuj_fotku("Barack Obama", "a.jpg", (DATA / "obama.jpg").read_bytes(), "Politici")
    r = S.importuj_fotku("Barack Obama", "b.jpg", (DATA / "obama2.jpg").read_bytes(), "Politici")
    assert not r.get("stejna")
    # skupinová fotka (víc tváří) se s portrétem nespojí
    r = S.importuj_fotku("Barack Obama", "c.jpg", (DATA / "two_people.jpg").read_bytes(), "Politici")
    assert not r.get("stejna")


def test_vykon_45mpx(tmp_path):
    """30 fotek 45 Mpx podruhé (všechny už tam jsou) – kolik trvá jedna? Měřítko: do 3 s na fotku na Linuxu."""
    img = cv2.imread(str(DATA / "obama.jpg"))
    velka = cv2.resize(img, (8256, 5504), interpolation=cv2.INTER_LINEAR)
    ok, buf = cv2.imencode(".jpg", velka, [cv2.IMWRITE_JPEG_QUALITY, 92]); data = buf.tobytes()
    osoba("Velky Hrac", "Hokej")
    t0 = time.time(); S.importuj_fotku("Velky Hrac", "v.jpg", data, "Hokej"); prvni = time.time() - t0
    (N.MEZIPAMET / "importy_fotek.json").unlink(missing_ok=True)      # bez paměti importů (fotka od kolegy, starší verze)
    data2 = cv2.imencode(".jpg", velka, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
    t0 = time.time(); r = S.importuj_fotku("Velky Hrac", "v2.jpg", data2, "Hokej"); druha = time.time() - t0
    print(f"\n45 Mpx: první import {prvni:.2f} s, opakovaný (porovnání obrazu) {druha:.2f} s, stejna={r.get('stejna')}")
    assert r.get("stejna")
    assert prvni < 3 and druha < 3, (prvni, druha)


# ---------------------------------------------------------------- export fotek tváří
def test_opakovany_export_nenecha_stare_soubory():
    """Export → hráč změní číslo (12 → 7) → export znovu: ve složce zůstane i 12_Petr_Stary.jpg.
    Při zpětném importu složky se pak nabízí „změnit na č. 12“ a u přejmenovaného hráče vznikne nový člověk."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n12;Petr Starý;\n", encoding="utf-8")
    osoba("Petr Starý", "Hokej", DATA / "obama.jpg")
    r = S.export_fotek_klubu("HC Test")
    assert [f.name for f in Path(r["slozka"]).iterdir()] == ["12_Petr_Starý.jpg"]
    S.cisla_z_importu([{"jmeno": "Petr Starý", "cislo": "7"}])
    r = S.export_fotek_klubu("HC Test")
    assert sorted(f.name for f in Path(r["slozka"]).iterdir()) == ["7_Petr_Starý.jpg"], sorted(f.name for f in Path(r["slozka"]).iterdir())


def test_export_jmena_se_znaky_a_klub_s_diakritikou():
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno;post\n5;Jean-Luc O'Neil;\n", encoding="utf-8")
    osoba("Jean-Luc O'Neil", "Hokej", DATA / "obama.jpg")
    r = S.export_fotek_klubu("HC Vitkovice ridera")            # i bez diakritiky
    assert Path(r["slozka"]).name == "HC Vítkovice Ridera"
    assert [f.name for f in Path(r["slozka"]).iterdir()] == ["5_Jean-Luc_O'Neil.jpg"]
    assert S._nazev_exportu("A/B: C", "3") == "3_AB_C"


def test_export_osoby_jen_s_vyrezem_a_zpetny_import():
    """Osoba jen s naučeným výřezem (bez fotky tváře) – export a zpětný import nesmí spadnout ani nic zdvojit."""
    from popisky.databaze import slozka_vyrezu
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n8;Jan Vyrez;\n", encoding="utf-8")
    d = slozka_vyrezu(N.normalizuj("Jan Vyrez")) / "plus"; d.mkdir(parents=True, exist_ok=True)
    img = cv2.imread(str(DATA / "obama.jpg"))
    cv2.imwrite(str(d / "abc123.jpg"), cv2.resize(img, (160, 160)))
    p = next((o for o in S.prehled()["osoby"] if o["jmeno"] == "Jan Vyrez"), None)
    print("\nprehled:", p and {k: p[k] for k in ("foto", "vyrez", "fotek", "nauceno")})
    r = S.export_fotek_klubu("HC Test")
    print("export:", r)
    soubory = list(Path(r["slozka"]).iterdir())
    if r["pocet"]:
        assert [f.name for f in soubory] == ["8_Jan_Vyrez.jpg"]
        x = S.importuj_fotku("Jan Vyrez", "8_Jan_Vyrez.jpg", soubory[0].read_bytes(), "Hokej")
        print("zpětný import:", x)


# ---------------------------------------------------------------- prehled(): pocet / vsech / s_tvari
def _klub(nazev="HC Test"):
    return next(k for k in S.prehled()["kluby"] if k["nazev"] == nazev)


def test_prehled_hrac_v_soupisce_i_v_kodech():
    _kody_pm()                                                  # 2 hráči s číslem + trenér
    k = _klub()
    assert (k["pocet"], k["vsech"]) == (2, 3), k
    osoba("Petr Starý", "Hokej", DATA / "obama.jpg")
    osoba("Jan Trenér", "Hokej", DATA / "biden.jpg")
    k = _klub()
    assert k["s_tvari"] == 2 and k["s_tvari"] <= k["vsech"], k


def test_prehled_hrac_ve_dvou_soupiskach():
    """Nedokončený přestup: hráč je v soupiskách dvou klubů. „Pozná podle tváře“ u jednoho z nich ho nepočítá, i když fotku má."""
    (N.SOUPISKY / "HC Aaa.csv").write_text("cislo;jmeno;post\n1;Jan Dvojity;\n2;Petr Aaa;\n", encoding="utf-8")
    (N.SOUPISKY / "HC Bbb.csv").write_text("cislo;jmeno;post\n9;Jan Dvojity;\n", encoding="utf-8")
    osoba("Jan Dvojity", "Hokej", DATA / "obama.jpg")
    a, b = _klub("HC Aaa"), _klub("HC Bbb")
    print("\nAaa", {x: a[x] for x in ("pocet", "vsech", "s_tvari")}, "Bbb", {x: b[x] for x in ("pocet", "vsech", "s_tvari")})
    assert a["s_tvari"] == 1 and b["s_tvari"] == 1, (a, b)


def test_prehled_po_cisle_z_importu_u_trenera_z_pm():
    _kody_pm()
    S.cisla_z_importu([{"jmeno": "Jan Trenér", "cislo": "34"}])
    k = _klub()
    assert (k["pocet"], k["vsech"]) == (3, 3), k


def test_cr_dvakrat_stejny_kod_po_zmene_cisla():
    """Hráč z kódů PM T12 dostane číslo 7, nový hráč z importu dostane uvolněné 12 → v CR je T12 dvakrát
    (starý Petr Starý i nový hráč) a T7 chybí – Photo Mechanic dosadí špatné jméno."""
    _kody_pm()
    S.cisla_z_importu([{"jmeno": "Petr Starý", "cislo": "7"}])
    zal, ch = S.zaloz_z_importu([{"jmeno": "Ondřej Nový", "klub": "HC Test", "cislo": "12"}])
    assert zal == ["Ondřej Nový"] and _soupiska()["Ondřej Nový"] == "12"
    kody = [r.split("\t")[0] for r in _cr().splitlines() if "\t" in r]
    assert kody.count("T12") == 1 and "T7" in kody, kody
