"""Audit A4 – scénář 4b: realistický export z Photo Mechanicu = nově zakódovaný JPEG, ale metadata (popisek, jména,
klíčová slova) z originálu zůstanou. Ignorované tváře, ruční rámeček a pořadí jmen se musí zachovat."""
import subprocess
import cv2
import numpy as np
from conftest import N, meta
from popisky import kontrola as K
from popisky.zpracovani import emb_dekod
from pomoc_a4_kopie import priprav, beh, stav, ocek


def test_4b_pm_export_s_metadaty():
    a, orig, zid, m = priprav()
    d = N.VSTUP / "export"; d.mkdir()
    k = d / "IMG_1.jpg"
    cv2.imwrite(str(k), cv2.imread(str(orig)), [cv2.IMWRITE_JPEG_QUALITY, 95])
    subprocess.run(["exiftool", "-q", "-charset", "iptc=UTF8", "-overwrite_original", "-tagsfromfile", str(orig), "-all:all", str(k)], check=True)
    assert meta(k)["osoby"] == m["osoby"]
    v = beh(a, [k])[0]
    s = stav(k)
    z0, z1 = K.nacti(zid), K.nacti(v["id"])
    print(f"\nnovy_zaznam={v['id'] != zid} jmena={v['jmena']} kontrola={v['kontrola']}\n stav={s}")
    for x in z1["subjekty"]:
        e = emb_dekod(x.get("e"))
        best = max(((float(e @ emb_dekod(y["e"])), y.get("osoba"), y.get("ignorovat")) for y in z0["subjekty"] if y.get("e")),
                   default=None) if e is not None else None
        print("   ", x.get("osoba"), x.get("problem"), "nejpodobnější v orig. záznamu:", best and (round(best[0], 3), best[1], best[2]))
    assert s == ocek(m)
