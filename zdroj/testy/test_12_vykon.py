"""Rychlost na fotkách z Nikonu Z8 (8256×5504, 45 Mpx)."""
import time, resource
import cv2, numpy as np
from conftest import N, DATA, osoba, akce
from popisky.zpracovani import Popisovac


def test_rychlost_45mpx():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    zaklad = cv2.resize(cv2.imread(str(DATA / "two_people.jpg")), (8256, 5504), interpolation=cv2.INTER_CUBIC)
    soubory = []
    for i in range(10):
        f = N.VSTUP / f"DSC_{i:04d}.jpg"
        cv2.imwrite(str(f), np.roll(zaklad, i * 40, axis=1), [cv2.IMWRITE_JPEG_QUALITY, 95])
        soubory.append(f)
    mb = sum(f.stat().st_size for f in soubory) / len(soubory) / 1e6
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    t0 = time.time(); p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); start = time.time() - t0
    casy = []
    for f in soubory:
        t = time.time(); v = p.zpracuj(f); casy.append(time.time() - t)
        assert sorted(v["jmena"]) == ["Barack Obama", "Joe Biden"]
    p.zavri()
    pamet = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    prum = sum(casy) / len(casy)
    print(f"\n   soubor ≈ {mb:.1f} MB, start {start:.1f} s, průměr {prum:.2f} s/fotka "
          f"(tento server: 2 jádra bez GPU) → 50 fotek ≈ {50*prum:.0f} s, max. paměť {pamet:.0f} MB")
    assert prum < 4.0
