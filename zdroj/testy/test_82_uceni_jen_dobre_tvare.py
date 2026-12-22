"""2.7.3 – helma / tvář z boku / malá tvář: v Kontrole se jméno zapíše, ale program se z ní neučí
(jinak by se hráč stal magnetem na všechny helmy z boku). Volba „Jen zapsat jméno“ v okně Kdo je to?."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.databaze import Databaze
from popisky.tvare import TvarovyModel, pohled, proc_neucit
from popisky.zpracovani import Popisovac

TD = __import__("pathlib").Path("/home/claude/testdata")


def test_pohled_rozezna_profil():
    m = TvarovyModel()
    img = cv2.imread(str(DATA / "obama.jpg"))
    t = m.najdi(img)[0]
    assert proc_neucit(*t["pohled"], sirka=t["box"][2]) == ""
    # stejná tvář „z boku“: body nosu posunuté k jednomu oku
    f = list(t["_f"]); f[8] = f[6] + 0.05 * (f[6] - f[4])
    n, o = pohled(f)
    assert n > 0.4 and proc_neucit(n, o, 200) == "profil"
    assert proc_neucit(0.05, 0.45, 20) == "mala"


def _zaznam(foto):
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Zapas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    cv2.imwrite(str(N.VSTUP / "f.jpg"), cv2.imread(str(foto)))
    zid = p.zpracuj(N.VSTUP / "f.jpg", znovu=True)["id"]; p.zavri()
    return K.nacti(zid)


def _fotek_bidena():
    return len(Databaze().osoba("Joe Biden").reference)


def test_profil_se_jmenem_ale_bez_uceni():
    foto = TD / "hokej_lavicka.jpg"
    if not foto.exists():
        foto = DATA / "two_people.jpg"
    z = _zaznam(foto)
    prof = [i for i, s in enumerate(z["subjekty"]) if s.get("po") and (s["po"][0] > 0.4 or s["po"][1] < 0.24) and not s.get("osoba")]
    if not prof:
        import pytest; pytest.skip("na testovací fotce není tvář z boku")
    pred = _fotek_bidena()
    K.uloz(z["id"], [{"i": prof[0], "co": "osoba", "jmeno": "Joe Biden"}])
    z2 = K.nacti(z["id"])
    assert z2["subjekty"][prof[0]]["osoba"] == "joe biden"            # jméno zapsané
    assert z2["subjekty"][prof[0]]["neuceno"] in ("profil", "mala")
    assert _fotek_bidena() == pred                                    # ale žádná nová fotka tváře
    assert "Joe Biden" in K.detail(z["id"])["popisek"]


def test_jen_zapsat_jmeno_i_u_dobre_tvare():
    z = _zaznam(DATA / "two_people.jpg")
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    pred = _fotek_bidena()
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden", "jen_jmeno": True}])
    assert _fotek_bidena() == pred
    assert K.nacti(z["id"])["subjekty"][i]["neuceno"] == "rucne"
    # bez volby se dobrá tvář naučí (fotka tváře přibude)
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert _fotek_bidena() == pred + 1 and "neuceno" not in K.nacti(z["id"])["subjekty"][i]


def test_dodatecne_neucit_smaze_naucenou_fotku():
    """2.7.8: tvář už naučená → znovu otevřít a zaškrtnout „Jen zapsat jméno“ = fotka tváře z této fotky u člověka zmizí."""
    z = _zaznam(DATA / "two_people.jpg")
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    pred = _fotek_bidena()
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert _fotek_bidena() == pred + 1
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden", "jen_jmeno": True}])
    assert _fotek_bidena() == pred and K.nacti(z["id"])["subjekty"][i]["neuceno"] == "rucne"
    assert "Joe Biden" in K.detail(z["id"])["popisek"]
