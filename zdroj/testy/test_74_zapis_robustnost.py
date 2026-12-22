"""2.6.0 – robustnost zápisu (audit B5): neúspěšný zápis se pozná, zbytek přerušeného zápisu nevadí,
IPTC v mezích normy, záznamy se zapisují atomicky."""
import shutil, subprocess
from pathlib import Path
import pytest
from conftest import N, DATA, osoba, akce, do_vstupu
from popisky.metadata import ExifTool, ChybaZapisu


def test_zbytek_preruseneho_zapisu_nevadi():
    from popisky.zpracovani import Popisovac
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Rob", popisek="Akce. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    f = do_vstupu(DATA / "obama2.jpg")[0]
    tmp = Path(str(f) + "_exiftool_tmp")
    tmp.write_bytes(b"\xff\xd8 rozpracovano")
    import os, time
    stary = time.time() - 600
    os.utime(tmp, (stary, stary))                         # zbytek po pádu (starší než 2 min)
    p = Popisovac(a, hlaseni=lambda *x: None, na_miste=True)
    try:
        v = p.zpracuj(f)
        assert p.et.precti(f)["popisek"] == v["popisek"]
    finally:
        p.zavri()


def test_neuspesny_zapis_je_chyba(tmp_path):
    f = tmp_path / "a.jpg"
    shutil.copy(DATA / "obama.jpg", f)
    Path(str(f) + "_exiftool_tmp").write_bytes(b"x")          # čerstvý zbytek = exiftool zápis odmítne
    et = ExifTool()
    try:
        with pytest.raises(ChybaZapisu):
            et.zapis(f, popisek="test")
    finally:
        et.zavri()


def test_iptc_v_mezich_normy(tmp_path):
    f = tmp_path / "a.jpg"
    shutil.copy(DATA / "obama.jpg", f)
    et = ExifTool()
    slovo = "HC Vítkovice Ridera – Mountfield HK, Tipsport extraliga ledního hokeje"
    popis = "Žluťoučký kůň úpěl ďábelské ódy. " * 70
    et.zapis(f, popisek=popis, pridat_slova=[slovo])
    kw = subprocess.run(["exiftool", "-b", "-IPTC:Keywords", str(f)], capture_output=True).stdout
    cap = subprocess.run(["exiftool", "-b", "-IPTC:Caption-Abstract", str(f)], capture_output=True).stdout
    m = et.precti(f)
    et.zapis(f, odebrat_slova=[slovo])                        # odebere i zkrácenou podobu v IPTC
    kw2 = subprocess.run(["exiftool", "-b", "-IPTC:Keywords", str(f)], capture_output=True).stdout
    et.zavri()
    assert 0 < len(kw) <= 64 and 0 < len(cap) <= 2000
    kw.decode("utf-8"); cap.decode("utf-8")                   # uříznuto po celých znacích
    assert m["popisek"] == " ".join(popis.split()) or m["popisek"].strip() == popis.strip()   # XMP plná hodnota
    assert slovo in m["klicova_slova"] and not kw2


def test_zaznam_se_zapisuje_atomicky(monkeypatch):
    """Pád uprostřed zápisu nesmí nechat useknutý záznam: zapisuje se do dočasného souboru a pak se přejmenuje."""
    from popisky import nastaveni as NN
    cil = N.KOREN / "test_atomicky.json"
    cil.write_text('{"puvodni": 1}', encoding="utf-8")
    import os
    def pad(*a, **k):
        raise OSError("pád")
    monkeypatch.setattr(os, "replace", pad)
    with pytest.raises(OSError):
        NN.zapis_atomicky(cil, '{"novy": 2}')
    assert cil.read_text(encoding="utf-8") == '{"puvodni": 1}'
    assert not [p for p in cil.parent.glob(".test_atomicky.json.*.tmp")]
    cil.unlink()
