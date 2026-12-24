"""Audit 3 F: zápis metadat z Kontroly na pozadí (ZAPIS) vs. zámek databáze N.ZAMEK_DB.
Server drží N.ZAMEK_DB po celou dobu každého POST /api/kontrola/* – zapisovač na pozadí ho po zápisu fotky
potřebuje taky (oprava záznamu). Čekání na zápis pod tímto zámkem nesmí okno zablokovat."""
import json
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


def _neznama(zid):
    z = K.nacti(zid)
    return next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))


def test_restart_s_dvema_cekajicimi_zapisy_dopise_popisek(monkeypatch):
    """Dvě rozhodnutí téže fotky rychle za sebou, program spadne dřív, než se cokoli zapíše. Značka v záznamu
    musí nést původní text fotky (z prvního zápisu) – jinak by se po startu popisek nedopsal (program by
    si myslel, že fotograf popisek upravil v PM, a jména v něm by nenašel)."""
    f, zid = _foto()
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    stary = K.ZAPIS.get("vlakno")
    if stary is not None:
        stary.join(40)                                             # zapisovač z dřívějška ať nic nepobere

    class Stoji:                                                   # zapisovač „nestihne“ nic (pád programu)
        def is_alive(self):
            return True
    monkeypatch.setitem(K.ZAPIS, "vlakno", Stoji())
    monkeypatch.setitem(K.ZAPIS, "fronta", {})
    pred = meta(f)["popisek"]
    i = _neznama(zid)
    with N.ZAMEK_DB:
        K.uloz(zid, [{"i": i, "co": "nova", "jmeno": "Petr Svoboda", "data": {"skupina": "Politici"}}])
    with N.ZAMEK_DB:
        K.uloz(zid, [{"i": i, "co": "nova", "jmeno": "Jan Novák", "data": {"skupina": "Politici"}}])
    z = json.loads(K._zaznam_cesta(zid).read_text(encoding="utf-8"))
    assert z["zapis_ceka"]["popisek_pred"].strip() == (pred or "").strip()
    # „restart“: fronta zmizí, při startu se čekající zápisy zařadí znovu
    monkeypatch.undo()
    K.ZAPIS["vlakno"] = None
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    assert K.obnov_zapisy() == 1
    assert K.pockej_na_zapis(30)
    m = meta(f)
    assert "Jan Novák" in m["popisek"] and "Petr Svoboda" not in m["popisek"], m["popisek"]
    z = K.nacti(zid)
    assert "Jan Novák" in z["popisek"] and "zapis_ceka" not in z


def test_slova_pod_zamkem_serveru_nezamrznou(monkeypatch):
    """„Kdo je to?“ a hned úprava klíčových slov téže fotky: POST /api/kontrola/slova běží pod N.ZAMEK_DB
    (server) a čeká na dopsání fotky – zapisovač ale ten zámek po zápisu potřebuje. Dřív to vždy
    vyčerpalo celý limit čekání (60 s zamrzlé okno i celá databáze)."""
    f, zid = _foto()
    puv = M.ExifTool.zapis

    def pomaly(self, *a, **k):
        time.sleep(0.8)
        return puv(self, *a, **k)
    monkeypatch.setattr(M.ExifTool, "zapis", pomaly)
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    puv_cekej = K._pockej_na_fotku
    monkeypatch.setattr(K, "_pockej_na_fotku", lambda foto, timeout=60: puv_cekej(foto, timeout=12))
    with N.ZAMEK_DB:                                   # jako server u POST /api/kontrola/uloz
        K.uloz(zid, [{"i": _neznama(zid), "co": "osoba", "jmeno": "Barack Obama"}])
    t = time.time()
    with N.ZAMEK_DB:                                   # jako server u POST /api/kontrola/slova
        K.uloz_slova(zid, ["Barack Obama", "Senát navíc"])
    assert time.time() - t < 8, time.time() - t
    assert K.pockej_na_zapis(30)
    m = meta(f)
    assert "Senát navíc" in m["klicova_slova"] and "Barack Obama" in m["popisek"]
    assert "zapis_ceka" not in json.loads(K._zaznam_cesta(zid).read_text(encoding="utf-8"))


def test_restart_po_dopsane_fotce_nevrati_stary_popisek(monkeypatch):
    """Pád mezi zápisem do fotky a uložením záznamu: po startu se zápis zopakuje. Fotka už nový text má –
    záznam se nesmí vrátit ke starému popisku (další opravy jmen by pak text ve fotce nenašly)."""
    f, zid = _foto()
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    monkeypatch.setattr(K, "_zarad_zapis", lambda u: None)
    with N.ZAMEK_DB:
        K.uloz(zid, [{"i": _neznama(zid), "co": "nova", "jmeno": "Jan Novák", "data": {"skupina": "Politici"}}])
    z = json.loads(K._zaznam_cesta(zid).read_text(encoding="utf-8"))
    K._zapis_do_fotky(dict(z["zapis_ceka"], zid=zid))          # fotka zapsaná, záznam už ne (pád)
    spravne = meta(f)["popisek"]
    monkeypatch.undo()
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    assert K.obnov_zapisy() == 1 and K.pockej_na_zapis(30)
    z = K.nacti(zid)
    assert meta(f)["popisek"] == spravne and spravne.count("Jan Novák") == 1, (meta(f)["popisek"], spravne)
    assert z["popisek"] == spravne
    assert "Jan Novák" in (z.get("popisek") or ""), z.get("popisek")
    assert "Jan Novák" in (z.get("jmena_text") or "")


def test_prepocet_neprepise_fotku_s_cekajicim_zapisem(monkeypatch):
    """Přepočet akce (po „Kdo je to?“ na jiné fotce) nesmí znovu popsat fotku, do které Kontrola ještě
    zapisuje (otevření fotky = prehodnot): souběžný exiftool na stejný soubor a starší stav by vyhrál."""
    f, zid = _foto()
    z0 = K.nacti(zid)
    assert K.ke_kontrole(z0) and not any(s.get("rucne") for s in z0["subjekty"])
    stary = K.ZAPIS.get("vlakno")
    if stary is not None:
        stary.join(40)

    class Stoji:
        def is_alive(self):
            return True
    monkeypatch.setitem(K.ZAPIS, "vlakno", Stoji())
    monkeypatch.setitem(K.ZAPIS, "fronta", {str(f): {"foto": str(f), "zid": zid}})   # čeká na zápis
    zp = K._zaznam_cesta(zid)
    pred = zp.read_bytes()
    zapisy = []
    puv = M.ExifTool.zapis
    monkeypatch.setattr(M.ExifTool, "zapis", lambda self, cesta, *a, **k: (zapisy.append(str(cesta)), puv(self, cesta, *a, **k))[1])
    assert K.prepocitej_akci("Senat")
    assert str(f) not in zapisy
    assert zp.read_bytes() == pred


def test_restart_s_nepripojenym_diskem_zapis_neztrati(monkeypatch):
    """Program se zavřel, než se zápis dopsal, a při dalším startu ještě není připojený NAS / disk s fotkami:
    čekající zápis se nesmí zahodit – dopíše se, až fotka zase bude."""
    f, zid = _foto()
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    monkeypatch.setattr(K, "_zarad_zapis", lambda u: None)          # pád dřív, než se cokoli zapsalo
    with N.ZAMEK_DB:
        K.uloz(zid, [{"i": _neznama(zid), "co": "nova", "jmeno": "Jan Novák", "data": {"skupina": "Politici"}}])
    monkeypatch.undo()
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    skryta = f.with_name("x.odpojeno")
    f.rename(skryta)                                                 # disk odpojený
    assert K.obnov_zapisy() == 0
    assert json.loads(K._zaznam_cesta(zid).read_text(encoding="utf-8")).get("zapis_ceka")
    skryta.rename(f)                                                 # další start, disk zase připojený
    assert K.obnov_zapisy() == 1 and K.pockej_na_zapis(30)
    assert "Jan Novák" in meta(f)["popisek"]
