"""Audit A3 – databáze tváří: přejmenování, sloučení, smazání, limit naučených, titulní fotka."""
import json
import cv2
from conftest import N, DATA, osoba, akce
from popisky import sprava as S, kontrola as K
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, uloz_naucene, uloz_vyrez, vyrezy_osoby, Databaze
from popisky.tvare import TvarovyModel


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True) for x in f]
    finally:
        p.zavri()


def _akce():
    return akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])


def test_prejmenovani_jmena_s_diakritikou_opravi_zaznamy():
    """Záznamy fotek se ukládají jako ASCII JSON („\\u00e1“) – přejmenování „Barák Obama“ je musí najít taky."""
    osoba("Barák Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "r1.jpg", 4))
    assert v["jmena"] == ["Barák Obama"]
    S.uloz_osobu("Barák Obama", {"jmeno": "Barack Obama", "skupina": "Politici"})
    z = K.nacti(v["id"])
    assert [s.get("osoba") for s in z["subjekty"] if s.get("osoba")] == ["barack obama"], \
        "záznam fotky pořád ukazuje na staré jméno"


def test_prejmenovani_pak_naucit_nevytvori_ducha():
    osoba("Barák Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "r2.jpg", 4))
    S.uloz_osobu("Barák Obama", {"jmeno": "Barack Obama", "skupina": "Politici"})
    naucit(hlaseni=lambda *_: None)
    g = nacti_naucene()
    assert "barák obama" not in g, f"po přejmenování vznikl v naučených duch staré osoby: {g.get('barák obama')}"


def test_prejmenovani_zachova_titulni_fotku():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", DATA / "obama2.jpg")
    o = Databaze().osoba("Barack Obama")
    druha = o.reference[1].name
    S.nastav_titulni("Barack Obama", soubor=druha)
    S.uloz_osobu("Barack Obama", {"jmeno": "Barack H. Obama", "skupina": "Politici"})
    o2 = next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Barack H. Obama")
    assert o2["foto"] == druha, "po přejmenování se titulní fotka ztratila"


def _nauc(jmeno, kolik, jas=0):
    m = TvarovyModel()
    img = cv2.convertScaleAbs(cv2.imread(str(DATA / "two_people.jpg")), alpha=1, beta=jas)
    tv = m.najdi(img, s_vyrezem=True)[:kolik]
    k = N.normalizuj(jmeno); g = nacti_naucene()
    z = g.setdefault(k, {"jmeno": jmeno, "plus": [], "minus": []})
    for t in tv:
        z["plus"].append(t["emb"]); uloz_vyrez(k, "plus", t["vyrez"])
    uloz_naucene(g)
    return k


def test_smazani_a_nove_zalozeni_bez_starych_naucenych():
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Politici"})
    k = _nauc("Jan Novák", 1)
    S.smaz_osoby(["Jan Novák"])
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Politici"})
    assert k not in nacti_naucene() and not vyrezy_osoby(k, "plus")


def test_limit_naucenych_sedi_s_vyrezy():
    """MAX_NAUCENYCH ořízne otisky, ale výřezy zůstanou – počet v Databázi a otisky se rozjedou
    a srovnej_naucene při startu limit zase obejde."""
    N.nastav_hodnotu("MAX_NAUCENYCH", "1")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = _akce()
    for i, jas in enumerate((4, 9)):
        _pop(a, _kop(DATA / "obama2.jpg", f"m{i}.jpg", jas))
        naucit(hlaseni=lambda *_: None)
    k = "barack obama"
    otisku, vyrezu = len(nacti_naucene()[k]["plus"]), len(vyrezy_osoby(k, "plus"))
    assert otisku == vyrezu, f"otisků {otisku}, výřezů {vyrezu}"
    S.srovnej_naucene()
    assert len(nacti_naucene()[k]["plus"]) <= 1, "po startu (srovnej_naucene) je otisků víc než MAX_NAUCENYCH"


def test_slouceni_prenese_naucene_plus_i_minus():
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Politici"})
    S.uloz_osobu(None, {"jmeno": "Jan Novák ml.", "skupina": "Politici"})
    _nauc("Jan Novák ml.", 1)
    g = nacti_naucene(); g["jan novák ml."]["minus"] = [g["jan novák ml."]["plus"][0]]; uloz_naucene(g)
    for f in vyrezy_osoby("jan novák ml.", "plus"):
        (f.parent.parent / "minus").mkdir(exist_ok=True); (f.parent.parent / "minus" / f.name).write_bytes(f.read_bytes())
    S.slouc_osoby("Jan Novák ml.", "Jan Novák")
    g = nacti_naucene()
    assert "jan novák ml." not in g
    assert len(g["jan novák"]["plus"]) == len(vyrezy_osoby("jan novák", "plus")) == 1
    assert len(g["jan novák"]["minus"]) == len(vyrezy_osoby("jan novák", "minus")) == 1


def test_slouceni_s_diakritikou_opravi_zaznamy():
    osoba("Barák Obama", "Politici", DATA / "obama.jpg")
    osoba("Barack Obama", "Politici")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "s1.jpg", 4))
    S.slouc_osoby("Barák Obama", "Barack Obama")
    z = K.nacti(v["id"])
    assert [s.get("osoba") for s in z["subjekty"] if s.get("osoba")] == ["barack obama"]
