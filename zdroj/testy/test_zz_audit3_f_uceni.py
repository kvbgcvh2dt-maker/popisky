"""Audit 3 F: učení (naucit) a souběžné rozhodnutí v Kontrole – záznam fotky se nesmí přepsat starou kopií."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, metadata as M
from popisky.zpracovani import Popisovac, naucit


def test_uceni_neprepise_rozhodnuti_z_kontroly(monkeypatch):
    """Učení běží (minuty u 1500 fotek) a fotograf mezitím v Kontrole určí tvář: učení si záznam načetlo
    dřív a uložilo ho celý zpět – ruční určení ze záznamu zmizelo (fotka i Kontrola by ho pak neznaly)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senat", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = N.VSTUP / "u.jpg"
    cv2.imwrite(str(f), cv2.imread(str(DATA / "two_people.jpg")))
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); r = p.zpracuj(f, znovu=True); p.zavri()
    zid = r["id"]
    z = K.nacti(zid)
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    et = M.ExifTool()
    try:                                            # fotograf mezitím upravil popisek v PM → učení fotku projde
        et.zapis(f, popisek="Na snímku Barack Obama v Senátu.")
    finally:
        et.zavri()
    puv = M.ExifTool.precti
    stav = {"hotovo": False}

    def precti(self, cesta, *a, **k):
        if not stav["hotovo"] and str(cesta) == str(f):
            stav["hotovo"] = True
            with N.ZAMEK_DB:                        # souběžné „Kdo je to?“ v okně
                K.uloz(zid, [{"i": i, "co": "nova", "jmeno": "Jan Novák", "data": {"skupina": "Politici"}}])
        return puv(self, cesta, *a, **k)
    monkeypatch.setattr(M.ExifTool, "precti", precti)
    naucit(hlaseni=lambda *_: None)
    assert stav["hotovo"]
    z = K.nacti(zid)
    assert any(s.get("osoba") == "jan novák" and s.get("rucne") for s in z["subjekty"]), z["subjekty"]
