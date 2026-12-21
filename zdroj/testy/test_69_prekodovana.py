"""Audit A4 – scénář 4: stejný snímek znovu uložený (export z PM: jiná komprese, zmenšenina, ořez o pár px).
Otisk záznamu nesedí → musí zafungovat rozpoznání podle tváří naučených v Kontrole."""
import cv2
import pytest
from conftest import N, meta
from popisky import kontrola as K
from pomoc_a4_kopie import priprav, beh, stav, ocek

VARIANTY = {
    "q95": lambda im: (im, 95),
    "q85": lambda im: (im, 85),
    "zmensena90": lambda im: (cv2.resize(im, None, fx=0.9, fy=0.9, interpolation=cv2.INTER_AREA), 92),
    "orez6px": lambda im: (im[6:-6, 6:-6], 92),
}


@pytest.mark.parametrize("var", list(VARIANTY))
def test_4_prekodovana(var):
    a, orig, zid, m = priprav()
    im, q = VARIANTY[var](cv2.imread(str(orig)))
    d = N.VSTUP / "export"; d.mkdir()
    k = d / "export.jpg"
    cv2.imwrite(str(k), im, [cv2.IMWRITE_JPEG_QUALITY, q])
    v = beh(a, [k])[0]
    s = stav(k)
    z = K.nacti(v["id"])
    print(f"\n### {var}: novy_zaznam={v['id'] != zid} jmena={v['jmena']} kontrola={v['kontrola']}"
          f"\n    slova={s['slova']}")
    for x in z["subjekty"]:
        print("    ", x.get("osoba"), x.get("navrh"), x.get("problem"), x.get("zdroj"), x["b"][:2])
    # 4 lidé určení v Kontrole podle tváře musí být poznaní vždy
    for j in ("Adam Prvni", "Bedrich Druhy", "Cyril Treti", "David Ctvrty"):
        assert j in s["osoby"], f"{j} nepoznán"
    assert "Barack Obama" not in s["osoby"]
    # plný požadavek: stejné jako originál (vč. ignorovaných, ručního rámečku, slov)
    assert s == ocek(m)
