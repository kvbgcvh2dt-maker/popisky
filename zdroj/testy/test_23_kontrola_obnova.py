"""Uživatelův případ: fotky popsané dřív, než byl člověk v databázi → v Kontrole ho určím jednou →
přehled „Popsat fotky“ se aktualizuje a ostatní fotky ke kontrole se vyřeší samy."""
import json, shutil, time, urllib.request
import pytest
from conftest import N, DATA, akce, hlavicky_aplikace
from popisky import server, kontrola as K
from popisky.metadata import ExifTool


def _get(url, c):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url + c, headers=hlavicky_aplikace(False))).read())


def _post(url, c, d):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url + c, json.dumps(d).encode(), hlavicky_aplikace())).read())


def _cekej(url, c, klic="bezi", limit=90):
    t = time.time()
    while time.time() - t < limit:
        s = _get(url, c)
        if not s[klic]:
            return s
        time.sleep(0.3)
    raise AssertionError("nedoběhlo")


def test_kontrola_aktualizuje_prehled_a_vyresi_ostatni_fotky():
    srv, port = server.spust_server(0)
    url = f"http://127.0.0.1:{port}"
    try:
        akce("Babiš Ostrava", popisek="Návštěva, %DATUM%, Ostrava. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
        for i, f in enumerate(("obama.jpg", "obama2.jpg", "obama_small.jpg")):
            shutil.copy(DATA / f, N.VSTUP / f"foto{i}.jpg")
        _post(url, "/api/spustit", {"akce": "Babiš Ostrava", "vstup": str(N.VSTUP), "na_miste": True})
        s = _cekej(url, "/api/prubeh?od_log=0&od_vys=0")
        assert len(s["vysledky"]) == 3 and all(v["kontrola"] and not v["jmena"] for v in s["vysledky"])

        # v Kontrole určím na první fotce nového člověka
        v0 = s["vysledky"][0]
        det = _get(url, f"/api/kontrola/detail?id={v0['id']}")
        i = next(i for i, t in enumerate(det["subjekty"]) if t.get("hlavni"))
        r = _post(url, "/api/kontrola/uloz", {"id": v0["id"], "prirazeni": [
            {"i": i, "co": "nova", "jmeno": "Barack Obama", "data": {"skupina": "Politici", "strana": "Demokraté"}}]})
        assert r.get("prepocet")
        p = _cekej(url, "/api/kontrola/prepocet")
        assert p["celkem"] == 2 and p["opraveno"] == 2

        # přehled „Popsat fotky“ ukazuje aktuální stav – bez štítku KONTROLA a se jménem i popiskem
        vys = {v["id"]: v for v in _get(url, "/api/vysledky")["vysledky"]}
        assert len(vys) == 3
        for v in vys.values():
            assert v["jmena"] == ["Barack Obama"], v
            assert not v["kontrola"], v
            assert "Na snímku Barack Obama." in v["popisek"]
        # a ve fotkách je to opravdu zapsané (KONTROLA zmizela)
        et = ExifTool()
        try:
            for f in N.VSTUP.glob("foto*.jpg"):
                m = et.precti(f)
                assert "Barack Obama" in m["popisek"] and "KONTROLA" not in m["klicova_slova"], (f, m)
        finally:
            et.zavri()
        assert all(a["ke_kontrole"] == 0 for a in _get(url, "/api/kontrola/seznam?jen=1")["akce"])
    finally:
        srv.shutdown()


def test_rucne_opravene_fotky_prepocet_nemeni():
    z = {"akce": "x", "subjekty": [{"x": 1, "hlavni": True, "problem": "neznámá osoba", "rucne": True}]}
    assert K.ke_kontrole(z) and any(s.get("rucne") for s in z["subjekty"])


def test_politik_se_pozna_i_na_akci_pro_fotbal():
    """Babiš je ve skupině Politici, fotky se ale popisovaly akcí „Vzor – fotbal“ (skupiny Fotbal)."""
    from conftest import osoba
    from popisky.zpracovani import Popisovac
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", strana="Demokraté")
    a = akce("Vzor – fotbal", popisek="Utkání, %DATUM%. [[Na snímku %JMENA%.]]", skupiny=["Fotbal"], format_jmena="{jmeno}")
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "x.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "x.jpg", znovu=True)
    finally:
        p.zavri()
    assert v["jmena"] == ["Barack Obama"] and not v["kontrola"], v


def test_odebrat_z_kontroly_fotku_nesmaze():
    from popisky.zpracovani import Popisovac
    a = akce("Odebrat", popisek="Akce. [[Na snímku %JMENA%.]]")
    shutil.copy(DATA / "obama.jpg", N.VSTUP / "x.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "x.jpg", znovu=True)
    finally:
        p.zavri()
    assert v["kontrola"] and any(f["id"] == v["id"] for f in K.seznam(jen_kontrola=True))
    assert K.odebrat([v["id"], "../../nastaveni"]) == 1
    assert not any(f["id"] == v["id"] for f in K.seznam())
    assert (N.VSTUP / "x.jpg").exists() and N.NASTAVENI_SOUBOR.exists()
    et = ExifTool()
    try:
        m = et.precti(N.VSTUP / "x.jpg")
    finally:
        et.zavri()
    assert "KONTROLA" not in m["klicova_slova"] and m["popisek"].startswith("Akce")


def test_presunout_do_ke_smazani():
    from popisky.zpracovani import Popisovac
    a = akce("Presun", popisek="Akce. [[Na snímku %JMENA%.]]")
    for n in ("a.jpg", "b.jpg"):
        shutil.copy(DATA / "obama.jpg", N.VSTUP / n)
    shutil.rmtree(K.KE_SMAZANI, ignore_errors=True)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        ids = [p.zpracuj(N.VSTUP / n, znovu=True)["id"] for n in ("a.jpg",)]
    finally:
        p.zavri()
    (K.KE_SMAZANI).mkdir(exist_ok=True); shutil.copy(DATA / "obama.jpg", K.KE_SMAZANI / "a.jpg")   # kolize názvu
    assert K.odebrat(ids, presunout=True) == 1
    assert not (N.VSTUP / "a.jpg").exists() and (K.KE_SMAZANI / "a-2.jpg").exists() and (N.VSTUP / "b.jpg").exists()
    assert not any(f["id"] in ids for f in K.seznam())
    shutil.rmtree(K.KE_SMAZANI)
