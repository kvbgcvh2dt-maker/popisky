"""Dva kroky: 1 · Načíst fotky (nic nezapíše) → Kontrola (oprava) → 2 · Popsat fotky (zapíše i s opravami)."""
import json, shutil, time, urllib.request
from conftest import N, DATA, akce, osoba, hlavicky_aplikace
from popisky import server, kontrola as K
from popisky.metadata import ExifTool


def _get(url, c):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url + c, headers=hlavicky_aplikace(False))).read())


def _post(url, c, d):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url + c, json.dumps(d).encode(), hlavicky_aplikace())).read())


def _cekej(url):
    for _ in range(300):
        s = _get(url, "/api/prubeh?od_log=0&od_vys=0")
        if not s["bezi"]:
            return s
        time.sleep(0.2)
    raise AssertionError


def _meta(f):
    et = ExifTool()
    try:
        return et.precti(f)
    finally:
        et.zavri()


def test_nacist_opravit_popsat():
    srv, port = server.spust_server(0)
    url = f"http://127.0.0.1:{port}"
    try:
        osoba("Barack Obama", "Politici", DATA / "obama.jpg", strana="Demokraté")
        akce("Senát", popisek="Jednání, %DATUM%. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
        shutil.copy(DATA / "obama2.jpg", N.VSTUP / "a.jpg")
        shutil.copy(DATA / "biden.jpg", N.VSTUP / "b.jpg")
        puvodni = {f: f.read_bytes() for f in N.VSTUP.glob("*.jpg")}

        # 1 · Načíst – do fotek se nic nezapíše
        _post(url, "/api/spustit", {"akce": "Senát", "vstup": str(N.VSTUP), "na_miste": True, "nanecisto": True})
        s = _cekej(url)
        v = {x["soubor"]: x for x in s["vysledky"]}
        assert v["a.jpg"]["nacteno"] and v["a.jpg"]["jmena"] == ["Barack Obama"]
        assert v["b.jpg"]["kontrola"] and "Na snímku" not in (v["b.jpg"]["popisek"] or "")
        assert all(f.read_bytes() == b for f, b in puvodni.items())                  # nic nezapsáno
        assert any(x["ke_kontrole"] for x in _get(url, "/api/kontrola/seznam?jen=1")["akce"])

        # Kontrola: na b.jpg určím nového člověka – stále se nic nezapisuje
        det = _get(url, f"/api/kontrola/detail?id={v['b.jpg']['id']}")
        i = next(i for i, t in enumerate(det["subjekty"]) if t.get("hlavni"))
        _post(url, "/api/kontrola/uloz", {"id": v["b.jpg"]["id"], "prirazeni": [
            {"i": i, "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}]})
        for _ in range(100):
            if not _get(url, "/api/kontrola/prepocet")["bezi"]:
                break
            time.sleep(0.2)
        assert (N.VSTUP / "b.jpg").read_bytes() == puvodni[N.VSTUP / "b.jpg"]
        assert "Na snímku Joe Biden." in K.nacti(v["b.jpg"]["id"])["popisek"]          # náhled popisku po opravě

        # 2 · Popsat – zapíše obě fotky i s opravou (bez nového rozpoznávání)
        _post(url, "/api/spustit", {"akce": "Senát", "vstup": str(N.VSTUP), "na_miste": True})
        s = _cekej(url)
        v = {x["soubor"]: x for x in s["vysledky"]}
        assert not v["a.jpg"]["nacteno"] and v["b.jpg"]["jmena"] == ["Joe Biden"] and not v["b.jpg"]["kontrola"]
        ma, mb = _meta(N.VSTUP / "a.jpg"), _meta(N.VSTUP / "b.jpg")
        assert "Na snímku Barack Obama." in ma["popisek"] and "Na snímku Joe Biden." in mb["popisek"]
        assert "KONTROLA" not in mb["klicova_slova"]
        # znovu „Popsat“ už popsané fotky přeskočí
        _post(url, "/api/spustit", {"akce": "Senát", "vstup": str(N.VSTUP), "na_miste": True})
        assert all(x.get("preskoceno") for x in _cekej(url)["vysledky"])
    finally:
        srv.shutdown()
