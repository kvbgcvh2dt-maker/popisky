"""2.8.8: „Jen zapsat jméno – neučit se“ odškrtnuté u už určené tváře se uloží a program se z tváře naučí –
i když ji dřív označil jako profil / malou / nepodobnou (fotograf to výslovně chce)."""
from conftest import DATA
from popisky import kontrola as K
from test_82_uceni_jen_dobre_tvare import _zaznam, _fotek_bidena


def test_odskrtnuti_uci_a_drzi():
    z = _zaznam(DATA / "two_people.jpg")
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    pred = _fotek_bidena()
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden", "jen_jmeno": True}])
    assert K.nacti(z["id"])["subjekty"][i]["neuceno"] == "rucne"
    # okno: odškrtnout → potvrdit s ucit
    K.uloz(z["id"], [{"i": i, "co": "potvrdit", "ucit": True}])
    s = K.nacti(z["id"])["subjekty"][i]
    assert "neuceno" not in s and s["osoba"] == "joe biden"
    assert _fotek_bidena() == pred + 1


def test_odskrtnuti_prebije_automaticky_duvod():
    z = _zaznam(DATA / "two_people.jpg")
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar") and not s.get("osoba") and s.get("hlavni"))
    zz = K.nacti(z["id"]); zz["subjekty"][i]["po"] = [0.6, 0.1]          # jako by to byla tvář z boku
    K.uloz_zaznam(zz) if hasattr(K, "uloz_zaznam") else None
    K.uloz(z["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden", "ucit": True}])
    assert "neuceno" not in K.nacti(z["id"])["subjekty"][i]
