"""2.7.7 – změna zkratky klubu (L → C) změní kódy hráčů hned: Kvalita už nehlásí „Stejný kód“ a kód se v textu přeloží."""
from conftest import N
from popisky.databaze import normalizuj
from popisky import pm, kvalita, kody
from popisky.databaze import Databaze


def test_zmena_zkratky_odstrani_stejny_kod():
    text = "L17\tJan Prvni\tTygri\nL20\tPetr Druhy\tTygri\n"
    pm.import_kodu(text, "Tygri.txt")
    text2 = "L17\tKarel Treti\tLitvinov\nL21\tOta Ctvrty\tLitvinov\n"
    pm.import_kodu(text2, "Litvinov.txt")
    z = pm.nacti_zkratky(); z.update({"Tygri": "L", "Litvinov": "L"}); pm.uloz_zkratky(z)
    typy = [x["detail"] for x in kvalita.kontrola()["nalezy"] if x["typ"] in ("stejny_kod", "stejna_zkratka")]
    assert typy == ["L"]                                          # 2.7.11: jedna zpráva „stejná zkratka klubů“
    z["Tygri"] = "C"; pm.uloz_zkratky(z)                          # uživatel změní písmeno
    db = Databaze()
    assert not [x for x in kvalita.kontrola()["nalezy"] if x["typ"] in ("stejny_kod", "stejna_zkratka")]
    assert db.osoby[normalizuj("Jan Prvni")].kod == "C17"
    assert db.osoby[normalizuj("Karel Treti")].kod == "L17"
