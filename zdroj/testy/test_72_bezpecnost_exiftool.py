"""2.6.0 – exiftool -stay_open: chybové hlášky (vadné / jen pro čtení soubory) se průběžně čtou,
exiftool se nezablokuje (dřív po ~64 kB stderr zamrzl)."""
import threading
from pathlib import Path
from popisky.metadata import ExifTool, ChybaZapisu


def test_chybove_hlasky_exiftoolu_nezablokuji_aplikaci(tmp_path):
    d = tmp_path
    for i in range(8):                                   # dlouhá cesta = delší hláška (urychlí test)
        d = d / ("slozka_" + "x" * 200 + str(i))
    d.mkdir(parents=True)
    vadne = []
    for i in range(5):
        p = d / f"vadna{i}.jpg"
        p.write_bytes(b"\xff\xd8\xff\xe0 poskozeny soubor z karty")
        vadne.append(p)
    et = ExifTool()
    hotovo = {"n": 0}

    def pis():
        for i in range(400):
            try:
                et.zapis(vadne[i % 5], popisek="Test")
            except ChybaZapisu:
                hotovo["n"] += 1                          # neúspěch se teď pozná (dřív „zapsáno“)
    t = threading.Thread(target=pis, daemon=True)
    t.start(); t.join(60)
    zaseknuto = t.is_alive()
    print("ZAPSANO_PRED_ZASEKNUTIM:", hotovo["n"], "delka_cesty:", len(str(vadne[0])))
    et.p.kill()
    assert not zaseknuto and hotovo["n"] == 400 and et.chyby
