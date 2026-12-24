"""Audit 7 L: tvář určená v Kontrole se uložila jako fotka tváře. Když fotograf potom v PM připsal do popisku
dalšího člověka, Učení fotku prošlo znovu a tutéž tvář uložilo ještě jako naučenou – v galerii dvakrát
(dvojnásobná váha jedné fotky, „magnet“)."""
import shutil

import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.databaze import Databaze, vyrezy_osoby
from popisky.metadata import ExifTool
from popisky.zpracovani import Popisovac, naucit


def test_urceni_z_kontroly_se_v_uceni_neuci_podruhe():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("tvar"))
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    assert K.pockej_na_zapis(60)
    assert any(f.name.startswith("kontrola-") for f in Databaze().osoba("Barack Obama").reference)
    et = ExifTool()
    try:
        et.zapis(N.VSTUP / "o.jpg", popisek="Na snímku Barack Obama a Joe Biden.")
    finally:
        et.zavri()
    naucit(hlaseni=lambda *_: None)
    assert not vyrezy_osoby("barack obama", "plus"), "tvář z Kontroly se naučila podruhé"
