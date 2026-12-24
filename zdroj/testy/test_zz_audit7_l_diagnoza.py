"""Audit 7 L: „Proč ho program nepozná?“ musí počítat stejně jako rozpoznávání:
- přísnější práh malé tváře / davu / slabého nálezu („pp“ v záznamu) – jinak rozbor tvrdí „pozná“, a program ho nepozná;
- tým akce zapsaný bez diakritiky („FC Banik Ostrava“) je tentýž klub – rozbor nesmí hlásit „mimo akci“."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, diagnoza_uceni as DU
from popisky.zpracovani import Popisovac


def _popis(a, src):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    f = N.VSTUP / "f.jpg"; cv2.imwrite(str(f), cv2.imread(str(src)))
    zid = p.zpracuj(f, znovu=True)["id"]
    p.zavri()
    return zid


def test_rozbor_pocita_s_prisnejsim_prahem_male_tvare():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    zid = _popis(a, DATA / "obama2.jpg")
    z = K.nacti(zid)
    s = next(s for s in z["subjekty"] if s.get("osoba") == "barack obama")
    assert DU.rozbor("Barack Obama")["vysledky"].get("pozna") == 1
    s["pp"] = 0.3                               # malá tvář v davu se slabým nálezem: práh 0,5 + 0,3
    K._uloz(z)
    from popisky.kontrola import _rozpoznavac
    from popisky.tvare import TvarovyModel
    from popisky.zpracovani import emb_dekod
    r = _rozpoznavac(z, Popisovac, TvarovyModel)
    assert r.rozpoznej_tvar(emb_dekod(s["e"]), 0.3)[1] != "jista"
    v = DU.rozbor("Barack Obama")["vysledky"]
    assert not v.get("pozna"), v


def test_rozbor_tym_akce_bez_diakritiky_neni_mimo_akci():
    (N.SOUPISKY / "FC Baník Ostrava.csv").write_text("10;Barack Obama\n", encoding="utf-8")
    osoba("Barack Obama", "Fotbal", DATA / "obama.jpg")
    a = akce("Zápas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Hokej"],
             tymy=[("FC Banik Ostrava", "")])
    zid = _popis(a, DATA / "obama2.jpg")
    z = K.nacti(zid)
    assert any(s.get("osoba") == "barack obama" for s in z["subjekty"])
    N.nastav_hodnotu("JISTA_SHODA", "0.72")     # 0,76: v akci pozná, mimo akci (+0,06) ne
    v = DU.rozbor("Barack Obama")["vysledky"]
    assert v.get("pozna") == 1 and not v.get("mimo_akci"), v
