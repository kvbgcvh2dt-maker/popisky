"""Audit A4 – HLAVNÍ SCÉNÁŘ uživatele: dvě bajtově stejné složky A a B (série 3 fotek).
A: popsat (nebo načíst) → Kontrola (noví hráči, 2× ignorovat, volitelně omyl Obama → „Není to X“ → správně,
ruční rámeček člověka bez tváře, +slovo „Ručně“, −slovo „Sport“) → zapsáno.
Program zavřít (nový Popisovac), popsat B. B musí dopadnout úplně stejně jako A, nic v Kontrole."""
import shutil
import cv2
import pytest
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K
from pomoc_a4_kopie import beh, stav

SERIE = 3


def _slozky():
    img = cv2.imread(str(DATA / "hokej_lavicka.jpg"))
    A, B = N.VSTUP / "A", N.VSTUP / "B"
    A.mkdir(parents=True); B.mkdir(parents=True)
    for k in range(SERIE):
        cv2.imwrite(str(A / f"IMG_{k}.jpg"), cv2.convertScaleAbs(img, alpha=1, beta=4 * k))
        shutil.copy2(A / f"IMG_{k}.jpg", B / f"IMG_{k}.jpg")       # B = 100% stejné soubory
    return sorted(A.glob("*.jpg")), sorted(B.glob("*.jpg"))


def _kontrola(zid, prvni, chyba):
    co = "nova" if prvni else "osoba"
    for i, j in {0: "Adam Prvni", 1: "Bedrich Druhy", 2: "Cyril Treti"}.items():
        K.uloz(zid, [{"i": i, "co": co, "jmeno": j, "data": {"skupina": "Hokej"}}])
    K.uloz(zid, [{"i": 3, "co": "ignorovat"}, {"i": 4, "co": "ignorovat"}])
    if chyba:
        K.uloz(zid, [{"i": 5, "co": "osoba", "jmeno": "Barack Obama"}])     # omyl
        K.uloz(zid, [{"i": 5, "co": "odebrat"}])                             # „Není to X“
    K.uloz(zid, [{"i": 5, "co": co, "jmeno": "David Ctvrty", "data": {"skupina": "Hokej"}}])
    K.uloz(zid, [{"i": -1, "novy": {"x": 0.25, "y": 0.62, "w": 0.06, "h": 0.12}, "co": co, "jmeno": "Emil Paty",
                  "data": {"skupina": "Hokej"}}])
    K.uloz_slova(zid, [s for s in K.detail(zid)["slova"] if s != "Sport"] + ["Ručně"])
    assert not K.ke_kontrole(K.nacti(zid))


def scenar(na_miste, znovu, chyba, b_pred_zapisem_a=False):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Zápas", popisek="Hokej. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"],
             klicova_slova=["Hokej", "Sport"])
    fa, fb = _slozky()
    va = beh(a, fa, nanecisto=b_pred_zapisem_a, na_miste=na_miste)            # A: popsat / jen načíst
    ids = [v["id"] for v in va]
    for n, zid in enumerate(ids):
        _kontrola(zid, n == 0, chyba)
    if b_pred_zapisem_a:
        vb = beh(a, fb, znovu=znovu, na_miste=na_miste)                      # B dřív, než se A zapíše
        beh(a, fa, na_miste=na_miste)                                       # pak Popsat A
    else:
        vb = beh(a, fb, znovu=znovu, na_miste=na_miste)                      # „zavřít program“ = nový Popisovac
    hot_a = fa if na_miste else [N.HOTOVO / a.nazev / f.name for f in fa]
    hot_b = fb if na_miste else [N.HOTOVO / a.nazev / f.name for f in fb]
    vys = []
    for f_a, f_b, v, zid in zip(hot_a, hot_b, vb, ids):
        sa, sb = stav(f_a), stav(f_b)
        z = K.nacti(zid)
        vys.append({"A": sa, "B": sb, "preskoceno": v is None,
                    "zaznam_cesta": z["cesta"], "ignor_v_zaznamu": sum(1 for s in z["subjekty"] if s.get("ignorovat")),
                    "ramecek_v_zaznamu": any(s.get("pridano") for s in z["subjekty"]),
                    "slova_rucne": z.get("slova_rucne")})
    return vys


OCEK = ['Bedrich Druhy', 'Emil Paty', 'Adam Prvni', 'David Ctvrty', 'Cyril Treti']


@pytest.mark.parametrize("na_miste,znovu,chyba,pred", [
    (True, False, False, False), (True, True, False, False),
    (True, False, True, False), (True, True, True, False),
    (False, False, False, False), (False, True, False, False),
    (True, False, False, True), (False, False, False, True),
])
def test_dve_stejne_slozky(na_miste, znovu, chyba, pred):
    vys = scenar(na_miste, znovu, chyba, pred)
    print(f"\n### na_miste={na_miste} znovu={znovu} omyl_Obama={chyba} B_pred_zapisem_A={pred}")
    for n, r in enumerate(vys):
        print(f"  foto{n}: preskoceno={r['preskoceno']} A.kontrola={r['A']['kontrola']} B.kontrola={r['B']['kontrola']}"
              f"\n     A.osoby={r['A']['osoby']}\n     B.osoby={r['B']['osoby']}"
              f"\n     A.slova={r['A']['slova']}\n     B.slova={r['B']['slova']}"
              f"\n     B.popisek={r['B']['popisek']}"
              f"\n     zaznam: cesta={r['zaznam_cesta'].split('vstup/')[-1]} ignor={r['ignor_v_zaznamu']} "
              f"ramecek={r['ramecek_v_zaznamu']} slova_rucne={r['slova_rucne']}")
    for r in vys:
        assert r["A"]["osoby"] == OCEK and not r["A"]["kontrola"], "A se pokazila"
        assert r["B"] == r["A"], "B nedopadla stejně jako A"
        assert r["ignor_v_zaznamu"] == 2 and r["ramecek_v_zaznamu"] and r["slova_rucne"] == ["Ručně"], "ztracená ruční rozhodnutí"
