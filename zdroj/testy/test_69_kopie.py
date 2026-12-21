"""Audit A4: pixelově stejná fotka (kopie, přejmenovaná, jiná metadata) po Kontrole popsaná znovu."""
import shutil
import pytest
from conftest import N, DATA, meta
from popisky import kontrola as K
from popisky.metadata import ExifTool
from pomoc_a4_kopie import priprav, beh, stav, ocek, zaznam_ok


def _kopie(src, slozka, jmeno):
    d = N.VSTUP / slozka
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, d / jmeno)
    return d / jmeno


def _over_original(orig, zid, m):
    assert stav(orig) == ocek(m), "originál se změnil"
    zo = zaznam_ok(zid)
    assert zo["ignorovano"] == 2 and zo["rucni_ramecek"] and zo["slova_rucne"] == ["Ručně"], zo
    assert not zo["kontrola"]


@pytest.mark.parametrize("znovu", [False, True])
def test_1_bajtova_kopie_jina_slozka(znovu):
    a, orig, zid, m = priprav()
    k = _kopie(orig, "zaloha", orig.name)
    v = beh(a, [k], znovu=znovu)[0]
    print("\nVYSL", v and (v["jmena"], v["kontrola"]), "ZAZN", zaznam_ok(zid), "KOPIE", stav(k))
    assert stav(k) == ocek(m)
    _over_original(orig, zid, m)


@pytest.mark.parametrize("znovu", [False, True])
def test_1c_kopie_z_karty_bez_metadat(znovu):
    a, orig, zid, m = priprav()
    k = _kopie(DATA / "hokej_lavicka.jpg", "karta", orig.name)
    v = beh(a, [k], znovu=znovu)[0]
    print("\nVYSL", v and (v["jmena"], v["kontrola"]), "ZAZN", zaznam_ok(zid), "KOPIE", stav(k))
    assert stav(k) == ocek(m)
    _over_original(orig, zid, m)


@pytest.mark.parametrize("slozka", ["zapas", "jinde"])
def test_2_prejmenovana(slozka):
    a, orig, zid, m = priprav()
    k = _kopie(orig, slozka, "PREJMENOVANO_77.jpg")
    v = beh(a, [k])[0]
    print("\nVYSL", v and (v["jmena"], v["kontrola"]), "KOPIE", stav(k))
    assert stav(k) == ocek(m)
    _over_original(orig, zid, m)


def test_2b_jen_prejmenovana():
    a, orig, zid, m = priprav()
    k = N.VSTUP / "zapas" / "NOVE_JMENO.jpg"
    orig.rename(k)
    v = beh(a, [k])[0]
    zo = zaznam_ok(zid)
    print("\nVYSL", v and (v["jmena"], v["kontrola"]), "ZAZN", zo, "KOPIE", stav(k))
    assert stav(k) == ocek(m)
    assert zo["ignorovano"] == 2 and zo["rucni_ramecek"] and zo["slova_rucne"] == ["Ručně"]
    assert zo["cesta"] == str(k)


def test_3_kopie_se_zmenenymi_metadaty():
    a, orig, zid, m = priprav()
    k = _kopie(orig, "pm", orig.name)
    et = ExifTool()
    try:
        et.zapis(k, popisek="Upraveno v PM: " + m["popisek"])
    finally:
        et.zavri()
    v = beh(a, [k])[0]
    print("\nVYSL", v and (v["jmena"], v["kontrola"], v["popisek"]), "KOPIE", stav(k))
    s = stav(k)
    assert s["osoby"] == m["osoby"] and not s["kontrola"]
    assert s["slova"] == ocek(m)["slova"]
    _over_original(orig, zid, m)


def test_5_original_smazan_kopie_zustala():
    a, orig, zid, m = priprav()
    k = _kopie(orig, "zaloha", orig.name)
    beh(a, [k])
    orig.unlink()
    z = K.nacti(zid)
    print("\ncesta:", z["cesta"])
    assert K.cesta_fotky(z) == k
    assert stav(k) == ocek(m)


def test_5b_oprava_v_kontrole_po_dvou_kopiich():
    a, orig, zid, m = priprav()
    k = _kopie(orig, "zaloha", orig.name)
    beh(a, [k])
    z = K.nacti(zid)
    print("\nKontrola ukazuje na", z["cesta"])
    det = K.detail(zid)
    i = next(s["i"] for s in det["subjekty"] if s["osoba"] == "Adam Prvni")
    K.uloz(zid, [{"i": i, "co": "nova", "jmeno": "Filip Sesty", "data": {"skupina": "Hokej"}}])
    print("orig", meta(orig)["osoby"], "kopie", meta(k)["osoby"])
    assert "Filip Sesty" in meta(orig)["osoby"] and "Filip Sesty" in meta(k)["osoby"]


def test_7_nanecisto_kopie():
    a, orig, zid, m = priprav()
    k = _kopie(DATA / "hokej_lavicka.jpg", "zaloha", "kopie.jpg")
    v = beh(a, [k], nanecisto=True)[0]
    print("\nVYSL", v and (v["jmena"], v["kontrola"]), "ZAZN", zaznam_ok(zid))
    if v is not None:
        assert not v["kontrola"] and v["jmena"] == m["osoby"]
    _over_original(orig, zid, m)
    beh(a, [k])
    assert stav(k) == ocek(m)
    _over_original(orig, zid, m)


def test_8_dve_kopie_v_jednom_behu():
    a, orig, zid, m = priprav()
    k1 = _kopie(orig, "zaloha", "a.jpg")
    k2 = _kopie(DATA / "hokej_lavicka.jpg", "zaloha", "b.jpg")
    vs = beh(a, [k1, k2])
    print("\nVYSL", [(v and (v["jmena"], v["kontrola"])) for v in vs], stav(k1), stav(k2))
    assert stav(k1) == ocek(m)
    assert stav(k2) == ocek(m)
    _over_original(orig, zid, m)
