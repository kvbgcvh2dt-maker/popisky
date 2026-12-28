"""2.7.8: Kontrola zapisuje metadata do fotky na pozadí – „Fotka je v pořádku“ / „Kdo je to?“ okno nezdrží,
ani když zápis trvá sekundy (45Mpx JPEG na NASu). Detail mezitím ukazuje nový popisek, nic se neztratí."""
import time
import cv2
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K, metadata as M
from popisky.zpracovani import Popisovac


def _foto():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senat", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    f = N.VSTUP / "x.jpg"
    cv2.imwrite(str(f), cv2.imread(str(DATA / "two_people.jpg")))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); r = p.zpracuj(f, znovu=True); p.zavri()
    return f, r["id"]


def test_ulozeni_neceka_na_pomaly_disk(monkeypatch):
    f, zid = _foto()
    puv = M.ExifTool.zapis

    def pomaly(self, *a, **k):
        time.sleep(1.5)
        return puv(self, *a, **k)
    monkeypatch.setattr(M.ExifTool, "zapis", pomaly)
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    z = K.nacti(zid)
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    t = time.time()
    d = K.uloz(zid, [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    assert time.time() - t < 1.2, time.time() - t                  # okno nečeká na zápis
    assert "Barack Obama" in d["popisek"]                          # detail ukazuje nový text hned
    t = time.time()
    K.hotovo_zbytek_ignorovat(zid)
    assert time.time() - t < 1.2
    assert K.pockej_na_zapis(30)
    m = meta(f)
    assert "Barack Obama" in m["popisek"] and "Barack Obama" in m["klicova_slova"]
    assert N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"] not in m["klicova_slova"]   # poslední stav (hotovo)
    assert K.stav_zapisu() == {"ceka": 0, "chyby": 0}


def test_synchronizace_pocka_kdyz_fotograf_pracuje(monkeypatch):
    """Automatická synchronizace se nespustí, dokud fotograf v Kontrole pracuje (max. 20 min odklad);
    plánovaná synchronizace už nestahuje a nenahrává všechno znovu (vynutit jen při startu)."""
    from popisky import server, synchronizace as S
    volani, spani = [], [0]

    def spi(_s):
        spani[0] += 1
        if spani[0] > 3:
            raise KeyboardInterrupt
    monkeypatch.setattr(server.time, "sleep", spi)
    monkeypatch.setattr(S, "mam_zmeny", lambda: True)
    monkeypatch.setattr(S, "je_cas", lambda: True)
    monkeypatch.setattr(S, "lze_nahrat_zmenu", lambda: True)
    monkeypatch.setattr(server, "_sdileni_beh", lambda **k: (volani.append((time.time(), k)), setattr(server.SYNC, "bezi", False)))
    monkeypatch.setitem(server.PRACE, "posledni", time.time())          # fotograf právě klikal v Kontrole
    try:
        server._sdileni_smycka(server._SMYCKA)
    except KeyboardInterrupt:
        pass
    assert len(volani) == 1 and volani[0][1]["vynutit"] is True        # jen úvodní synchronizace po startu
    volani.clear(); spani[0] = 0
    monkeypatch.setitem(server.PRACE, "posledni", 0.0)                 # klid → normální plán, bez vynucení
    try:
        server._sdileni_smycka(server._SMYCKA)
    except KeyboardInterrupt:
        pass
    assert volani and all(k["vynutit"] is False for _t, k in volani[1:])
