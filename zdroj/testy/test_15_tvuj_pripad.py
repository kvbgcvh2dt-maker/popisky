"""Lukášův případ z Photo Mechanicu: fotka už má popisek, akce ze starší verze má PREPSAT_POPISEK: ne."""
import shutil, subprocess, json
from conftest import N, DATA, osoba, do_vstupu, meta
from popisky.zpracovani import Popisovac

XMP = "/mnt/user-data/uploads/8942efe6-popisek_jak.XMP"
STARA_AKCE = """# Vzorová akce bez čísel dresů – jen tváře.
POPISEK:
Ostrava, 13. 12. 2026 – Zasedání zastupitelstva města Ostravy. [[Na snímku %JMENA%.]] Foto: Lukáš Kaboň

FORMAT_JMENA: {popis} {jmeno}
ZLEVA: zleva
SKUPINY: Politici
TYMY:

KLICOVA_SLOVA: politika, zastupitelstvo, Ostrava
PREPSAT_POPISEK: ne
"""


def test_popisek_se_zapise_do_description_caption():
    osoba("Andrej Babiš", "Politici", DATA / "obama.jpg")            # testovací tvář pod jeho jménem
    (N.AKCE / "Vzor – politika.txt").write_text(STARA_AKCE, encoding="utf-8")
    a = N.nacti_akci(N.AKCE / "Vzor – politika.txt")
    assert a.prepsat_popisek is True                                   # stará akce -> nové chování
    f, = do_vstupu(DATA / "obama2.jpg")
    subprocess.check_call(["exiftool", "-q", "-overwrite_original", "-tagsfromfile", XMP, "-all:all", str(f)])
    subprocess.check_call(["exiftool", "-q", "-overwrite_original", "-charset", "iptc=UTF8",
                           "-XMP-dc:Description=Lukáš Kaboň – Nikon Z8", "-IPTC:Caption-Abstract=Lukáš Kaboň – Nikon Z8", str(f)])
    assert meta(f)["popisek"] == "Lukáš Kaboň – Nikon Z8"               # starý popisek (z foťáku / šablony)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    v = p.zpracuj(f); p.zavri()
    ocekavano = "Ostrava, 13. 12. 2026 – Zasedání zastupitelstva města Ostravy. Na snímku Andrej Babiš. Foto: Lukáš Kaboň"
    m = meta(f)
    assert v["popisek"] == ocekavano and m["popisek"] == ocekavano
    assert m["osoby"] == ["Andrej Babiš"]
    iptc = json.loads(subprocess.check_output(["exiftool", "-j", "-charset", "iptc=UTF8", "-IPTC:Caption-Abstract",
                                               "-XMP-dc:Description", str(f)]))[0]
    assert iptc["Caption-Abstract"] == ocekavano and iptc["Description"] == ocekavano   # IPTC i XMP (čte PM)


def test_ulozena_akce_si_volbu_pamatuje():
    a = N.Akce(nazev="x", popisek="A %JMENA%", prepsat_popisek=False)
    N.uloz_akci(a, N.AKCE / "x.txt")
    assert N.nacti_akci(N.AKCE / "x.txt").prepsat_popisek is False     # vědomě vypnuté zůstane vypnuté
    assert N.Akce(nazev="y").prepsat_popisek is True


def test_popisek_s_jmena_z_pm_se_jen_doplni():
    """Text z Lukášova XMP obsahuje %JMENA% – bere se jako šablona z PM a jméno se doplní do ní."""
    osoba("Andrej Babiš", "Politici", DATA / "obama.jpg")
    (N.AKCE / "p.txt").write_text(STARA_AKCE, encoding="utf-8")
    f, = do_vstupu(DATA / "obama2.jpg")
    subprocess.check_call(["exiftool", "-q", "-overwrite_original", "-tagsfromfile", XMP, "-all:all", str(f)])
    p = Popisovac(N.nacti_akci(N.AKCE / "p.txt"), hlaseni=lambda *_: None, na_miste=True)
    v = p.zpracuj(f); p.zavri()
    assert v["popisek"].endswith("Zasedání zastupitelstva města Ostravy. Na snímku Andrej Babiš. Foto: Lukáš Kaboň")


def test_persons_shown_bez_duplicit_a_nahrazeni():
    from popisky.metadata import ExifTool
    f, = do_vstupu(DATA / "obama2.jpg")
    et = ExifTool()
    et.zapis(f, osoby=["A", "B"]); assert meta(f)["osoby"] == ["A", "B"]
    et.zapis(f, osoby=["B", "B"]); assert meta(f)["osoby"] == ["B"]
    et.zapis(f, osoby=[]); assert meta(f)["osoby"] == []
    et.zavri()
