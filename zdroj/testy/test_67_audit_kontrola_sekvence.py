"""Audit A2 – Kontrola: sekvence akcí fotografa a jejich dopad na fotku a záznam."""
import json, threading, urllib.request
import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce, meta, hlavicky_aplikace
from popisky import kontrola as K, sprava as S, server
from popisky.zpracovani import Popisovac


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _akce(**kw):
    kw.setdefault("popisek", "[[Na snímku %JMENA%.]]")
    return akce("Senát", format_jmena="{jmeno}", skupiny=["Politici"], **kw)


def _neznamy(zid):
    return next(s["i"] for s in K.detail(zid)["subjekty"] if s["hlavni"] and not s["osoba"])


def _pozadi(jm, jas=2):
    """Obama velký vpředu, Biden zmenšený (osoba v pozadí)."""
    img = cv2.convertScaleAbs(cv2.imread(str(DATA / "two_people.jpg")), alpha=1, beta=jas)
    H, W = img.shape[:2]
    prava = img[:, W // 2:].copy()
    img[:, W // 2:] = cv2.blur(prava, (61, 61))
    mal = cv2.resize(prava, None, fx=0.4, fy=0.4)
    img[H - mal.shape[0]:, W - mal.shape[1]:] = mal
    cv2.imwrite(str(N.VSTUP / jm), img)
    return N.VSTUP / jm


# ------------------------------------------------------------------ prehodnot a osoba v pozadí
def test_prehodnot_neudela_z_pozadi_hlavni_osobu():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _pozadi("p1.jpg"))
    z = K.nacti(v["id"])
    pozadi = [s for s in z["subjekty"] if not s.get("hlavni") and s.get("e")]
    assert pozadi, "předpoklad testu: Biden je v pozadí"
    assert not K.ke_kontrole(z)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    # stejný snímek popsaný znovu s Bidenem v databázi: Biden je poznaný, ale v pozadí -> do popisku nepatří
    v2, = _pop(_akce(), _pozadi("p2.jpg", 6))
    assert v2["jmena"] == ["Barack Obama"]
    K.prehodnot(v["id"])                                      # otevření fotky v Kontrole
    assert meta(N.VSTUP / "p1.jpg")["osoby"] == ["Barack Obama"]   # teď: ["Barack Obama", "Joe Biden"]


# ------------------------------------------------------------------ dvakrát stejný člověk na fotce
def test_urcit_druhou_tvar_jako_cloveka_uz_na_fotce():
    """Program poznal Obamu (vlevo). Fotograf určí pravou tvář taky jako Obamu.
    Jeden člověk je na fotce jednou – levá tvář by neměla zůstat zeleně „Obama“ bez upozornění."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "d.jpg", 3))
    K.uloz(v["id"], [{"i": _neznamy(v["id"]), "co": "osoba", "jmeno": "Barack Obama"}])
    d = K.detail(v["id"])
    assert sum(1 for s in d["subjekty"] if s["osoba"] == "Barack Obama") == 1


# ------------------------------------------------------------------ ruční rámeček – pořadí
def test_rucni_ramecek_poradi_zleva():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    S.uloz_osobu(None, {"jmeno": "Kamala Harris", "skupina": "Politici"})
    S.uloz_osobu(None, {"jmeno": "Nancy Pelosi", "skupina": "Politici"})
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "e.jpg", 3))
    K.uloz(v["id"], [{"i": -1, "co": "osoba", "jmeno": "Kamala Harris", "novy": {"x": 0.0, "y": 0.5, "w": 0.05, "h": 0.1}}])
    K.uloz(v["id"], [{"i": -1, "co": "osoba", "jmeno": "Nancy Pelosi", "novy": {"x": 0.45, "y": 0.5, "w": 0.05, "h": 0.1}}])
    assert meta(N.VSTUP / "e.jpg")["osoby"] == ["Kamala Harris", "Barack Obama", "Nancy Pelosi", "Joe Biden"]


# ------------------------------------------------------------------ přejmenování osoby
def test_prejmenovani_nezmaze_jmeno_z_popisku():
    from popisky.metadata import ExifTool
    S.uloz_osobu(None, {"jmeno": "Petr Starosta", "skupina": "Politici"})
    S.uloz_osobu(None, {"jmeno": "Jan Host", "skupina": "Politici"})
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "two_people.jpg", "f.jpg", 3)
    et = ExifTool(); et.zapis(f, popisek="Jednání. [[Na snímku %JMENA%.]] Hosty byli Petr Starosta a Jan Host."); et.zavri()
    v, = _pop(a, f)
    assert "Petr Starosta" in meta(f)["osoby"]
    S.uloz_osobu("Petr Starosta", {"jmeno": "Petr Starosta Novák", "skupina": "Politici"})
    assert "petr starosta novák" in K.nacti(v["id"]).get("z_popisku")
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i, "co": "ignorovat"}])
    assert "Petr Starosta Novák" in meta(f)["osoby"]          # teď: zmizí úplně


# ------------------------------------------------------------------ přepočet akce: klíčová slova, souběh
def test_prepocet_zachova_rucni_klicova_slova_po_uprave_popisku_v_pm():
    from popisky.metadata import ExifTool
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = _akce(klicova_slova=["politika"])
    f = _kop(DATA / "two_people.jpg", "g.jpg", 3)
    v, = _pop(a, f)
    K.uloz_slova(v["id"], ["Barack Obama", "extra"])               # „politika“ pryč, „extra“ navíc
    assert "politika" not in meta(f)["klicova_slova"]
    et = ExifTool(); et.zapis(f, popisek="Můj vlastní text z PM."); et.zavri()
    K.prepocitej_akci("Senát")
    m = meta(f)
    assert "extra" in m["klicova_slova"] and "politika" not in m["klicova_slova"]
    assert K.nacti(v["id"]).get("slova_rucne") == ["extra"]


def test_uloz_behem_prepoctu_neprepise_rucni_rozhodnuti():
    """Přepočet akce si na začátku zapamatuje, které fotky nemají ruční zásah. Fotograf mezitím na jedné z nich
    určí člověka -> přepočet ji pak rozpozná celou znovu a jeho rozhodnutí přepíše."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    S.uloz_osobu(None, {"jmeno": "Kamala Harris", "skupina": "Politici"})
    a = _akce()
    f1, f2 = _kop(DATA / "two_people.jpg", "h1.jpg", 3), _kop(DATA / "two_people.jpg", "h2.jpg", 7)
    v1, v2 = _pop(a, f1, f2)
    puvodni = Popisovac.zpracuj
    hotovo = {}

    def zpracuj(self, soubor, *a_, **kw):
        if not hotovo:                                         # fotograf klikne během přepočtu (první fotky)
            hotovo[1] = True
            K.uloz(v2["id"], [{"i": _neznamy(v2["id"]), "co": "ignorovat"}])     # „Osoba v pozadí“
        return puvodni(self, soubor, *a_, **kw)
    Popisovac.zpracuj = zpracuj
    try:
        K.prepocitej_akci("Senát")
    finally:
        Popisovac.zpracuj = puvodni
    z2 = K.nacti(v2["id"])
    assert any(s.get("ignorovat") for s in z2["subjekty"]) and not K.ke_kontrole(z2)
    assert "KONTROLA" not in meta(f2)["klicova_slova"]


# ------------------------------------------------------------------ „Fotka je v pořádku“ spouští přepočet?
@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def _post(port, cesta, data):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())
    return json.loads(urllib.request.urlopen(r).read())


def test_hotovo_s_potvrzenim_spusti_prepocet(port):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "two_people.jpg", "i.jpg", 3))
    z = K.nacti(v["id"])
    for s in z["subjekty"]:
        if s.get("osoba"):
            s["problem"] = "tvář = Barack Obama, ale číslo 9 = Někdo"     # nejistý výsledek, který hotovo potvrdí
    K._uloz(z)
    r = _post(port, "/api/kontrola/hotovo", {"id": v["id"]})
    assert r.get("prepocet")                                   # „uloz“ s potvrzením přepočet spouští, hotovo ne
