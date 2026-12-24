"""Audit 7 L: sloučení osob s naučenými tvářemi – otisků v galerii musí být přesně tolik, kolik je výřezů
(stejná naučená tvář u obou osob se nesmí započítat dvakrát a vrátit se po „Zapomenout“)."""
import cv2
from conftest import N, DATA, osoba
from popisky import sprava as S
from popisky.databaze import nacti_naucene, uloz_naucene, uloz_vyrez, vyrezy_osoby
from popisky.tvare import TvarovyModel


def _nauc(m, klic, *fotky):
    g = nacti_naucene(m.id)
    for f in fotky:
        img = cv2.imread(str(f))
        t = m.najdi(img, s_vyrezem=True)[0]
        uloz_vyrez(klic, "plus", t["vyrez"])
        g.setdefault(klic, {"jmeno": klic, "plus": [], "minus": []})["plus"].append(t["emb"])
    uloz_naucene(g, m.id)


def test_slouceni_nezdvoji_naucene_otisky():
    m = TvarovyModel()
    osoba("Jan Novák", "Fotbal", DATA / "obama.jpg")
    osoba("Jan Novak", "Fotbal", DATA / "obama_small.jpg")
    _nauc(m, "jan novák", DATA / "obama2.jpg", DATA / "two_people.jpg")
    _nauc(m, "jan novak", DATA / "obama2.jpg")             # stejná tvář naučená i u duplicitní osoby
    S.slouc_osoby("Jan Novak", "Jan Novák")
    vyr = vyrezy_osoby("jan novák", "plus")
    g = nacti_naucene(m.id)
    assert "jan novak" not in g
    assert len(g["jan novák"]["plus"]) == len(vyr) == 2, (len(g["jan novák"]["plus"]), len(vyr))
