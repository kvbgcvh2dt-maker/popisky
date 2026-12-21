"""Audit A3 – učení z hotových fotek (naucit). Testy, které mají projít, až budou chyby opravené."""
import cv2
from conftest import N, DATA, osoba, akce
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, vyrezy_osoby
from popisky.metadata import ExifTool


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _pm(f, popisek, osoby):
    et = ExifTool()
    try:
        et.zapis(f, popisek=popisek, osoby=osoby)
    finally:
        et.zavri()


def _ticho():
    return naucit(hlaseni=lambda *_: None)


def _akce(popisek="[[Na snímku %JMENA%.]]"):
    return akce("Senát", popisek=popisek, format_jmena="{jmeno}", skupiny=["Politici"])


def test_nanecisto_nacteni_neni_omyl():
    """Jen „Načíst fotky“ (nic se nezapsalo) a pak „Naučit“: program nesmí poznané lidi brát jako omyly."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v, = _pop(_akce(), _kop(DATA / "obama2.jpg", "n1.jpg", 4), nanecisto=True)
    assert v["jmena"] == ["Barack Obama"]
    _ticho()
    g = nacti_naucene()
    assert not (g.get("barack obama") or {}).get("minus"), "z nezapsaného náhledu vznikl omyl „to není Obama“"


def test_popisek_bez_jmen_jmena_jen_v_person_shown():
    """Šablona bez %JMENA% – jména jsou jen v Person Shown. Učení je nesmí brát jako smazaná."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    _pop(_akce("Zasedání Senátu v Praze."), _kop(DATA / "obama2.jpg", "p1.jpg", 4))
    _ticho()
    g = nacti_naucene().get("barack obama") or {}
    assert not g.get("minus"), "jméno v Person Shown, popisek bez jmen → zapamatován omyl"
    assert len(g.get("plus", [])) == 1


def test_jmeno_jako_podretezec_jineho():
    """Program napsal „Jan Novák“, fotograf opravil na „Jan Nováková“ → Novák omyl, Nováková naučená."""
    osoba("Jan Novák", "Politici", DATA / "obama.jpg")
    osoba("Jan Nováková", "Politici")                       # zatím bez fotky
    f = _kop(DATA / "obama2.jpg", "s1.jpg", 4)
    v, = _pop(_akce(), f)
    assert v["jmena"] == ["Jan Novák"]
    _pm(f, "Na snímku Jan Nováková.", ["Jan Nováková"])
    _ticho()
    g = nacti_naucene()
    assert not (g.get("jan novák") or {}).get("plus"), "Novákovi se naučila tvář, kterou fotograf přepsal na Novákovou"
    assert (g.get("jan novák") or {}).get("minus")
    assert len((g.get("jan nováková") or {}).get("plus", [])) == 1


def test_prohozena_jmena():
    """Program prohodil dva lidi (zleva Biden, Obama), fotograf opravil pořadí → nic špatně naučit nesmí."""
    osoba("Barack Obama", "Politici", DATA / "biden.jpg")   # omylem prohozené fotky v databázi
    osoba("Joe Biden", "Politici", DATA / "obama.jpg")
    f = _kop(DATA / "two_people.jpg", "w1.jpg", 4)            # Obama vlevo, Biden vpravo
    v, = _pop(_akce(), f)
    assert v["jmena"] == ["Joe Biden", "Barack Obama"]
    _pm(f, "Na snímku Barack Obama a Joe Biden.", ["Barack Obama", "Joe Biden"])
    _ticho()
    g = nacti_naucene()
    # tvář vlevo (skutečný Obama) se nesmí naučit jako Biden a naopak
    import cv2
    from popisky.tvare import TvarovyModel
    m = TvarovyModel()
    tv = sorted(m.najdi(cv2.imread(str(DATA / "two_people.jpg"))), key=lambda t: t["box"][0])
    ob, bi = tv[0]["emb"], tv[1]["emb"]                       # skutečný Obama vlevo, Biden vpravo
    for e in (g.get("barack obama") or {}).get("plus", []):
        assert float(e @ ob) > float(e @ bi), "Obama se naučil Bidenovu tvář"
    for e in (g.get("joe biden") or {}).get("plus", []):
        assert float(e @ bi) > float(e @ ob), "Biden se naučil Obamovu tvář"


def test_opakovane_uceni_po_zmene_nepridava_duplicity():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    osoba("Jan Novák", "Politici")
    f = _kop(DATA / "two_people.jpg", "d1.jpg", 4)
    _pop(_akce(), f)
    _ticho()
    assert len(nacti_naucene()["barack obama"]["plus"]) == 1
    _pm(f, "Na snímku Barack Obama a Joe Biden, vzadu Jan Novák.", ["Barack Obama", "Joe Biden", "Jan Novák"])
    _ticho()
    g = nacti_naucene()
    nv = len(vyrezy_osoby("barack obama", "plus"))
    assert len(g["barack obama"]["plus"]) == nv == 1, f"otisků {len(g['barack obama']['plus'])}, výřezů {nv}"


def test_oprava_po_uceni_zrusi_drive_naucenou_tvar():
    """Naučit spuštěné dřív, než fotograf v PM opravil jméno: po opravě nesmí u špatné osoby zůstat plus."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    f = _kop(DATA / "obama2.jpg", "o1.jpg", 4)
    _pop(_akce(), f)
    _ticho()                                                 # program zatím „potvrdil“ Obamu
    _pm(f, "Na snímku Joe Biden.", ["Joe Biden"])           # (dejme tomu) fotograf to opravil
    _ticho()
    g = nacti_naucene()
    assert not g["barack obama"].get("plus"), "stará naučená tvář zůstala – Obama má tutéž tvář v plus i minus"


def test_jmeno_v_jine_podobe_pro_jazyk_popisku():
    """Maďarský popisek píše jméno v maďarském pořadí (jmena hu) – učení ho musí poznat, ne brát jako smazané."""
    from popisky.databaze import zapis_info
    d = osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    zapis_info(d, {"strana": "", "popisy": {}, "jmena": {"hu": "Obama Barack"}})
    a = akce("Szenátus", popisek="[[A képen %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], jazyk="hu")
    v, = _pop(a, _kop(DATA / "obama2.jpg", "h1.jpg", 4))
    assert "Obama Barack" in v["popisek"]
    _ticho()
    g = nacti_naucene().get("barack obama") or {}
    assert not g.get("minus"), "správně poznaný Obama v maďarském popisku zapamatován jako omyl"
