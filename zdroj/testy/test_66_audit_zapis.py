"""Audit A1 – druhá dávka: dres vs. tvář, přepis po Kontrole, formáty jmen, nanečisto, KONTROLA."""
import cv2
import numpy as np
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K, dresy
from popisky.zpracovani import Popisovac, formatuj_jmeno, spoj_jmena, vypln_popisek, chybejici_funkce
from popisky.databaze import Osoba
from popisky.metadata import ExifTool


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False, znovu=True):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=znovu, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _zapis(f, **kw):
    et = ExifTool()
    try:
        et.zapis(f, **kw)
    finally:
        et.zavri()


# ---------------------------------------------------------------- chyby
def test_dres_a_tvar_stejny_clovek_dvakrat(monkeypatch):
    """Obama vlevo poznaný tváří (jistě). U neznámé tváře vpravo se z dresu přečte číslo, které na soupisce patří Obamovi.
    Oba subjekty = Obama, do popisku se zapíše jednou a fotka NENÍ ke kontrole (jeden z nich je určitě špatně)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("H", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    a.tymy = [("Klub", "")]
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.tymy = [("Klub", None)]
        monkeypatch.setattr(dresy, "DOSTUPNE", True)
        monkeypatch.setattr(dresy, "najdi_postavy", lambda img: [])
        monkeypatch.setattr(p, "rozpoznej_dres", lambda img, box, **k: ("barack obama", "17", "", "číslo 17", []))
        f = _kop(DATA / "two_people.jpg", "h.jpg", 2)
        v = p.zpracuj(f, znovu=True)
    finally:
        p.zavri()
    z = K.nacti(v["id"])
    obama = [s for s in z["subjekty"] if s.get("osoba") == "barack obama"]
    assert len(obama) == 2                                   # stav, který test vytváří
    assert v["kontrola"] and K.ke_kontrole(z), "stejný člověk 2× na fotce (tvář + číslo) bez KONTROLY"


def test_prepis_po_uprave_v_pm_neprazdna_veta():
    """Zapsáno „Na snímku Barack Obama.“, fotograf v PM doplní „Foto: archiv“, pak v Kontrole Obamu ignoruje.
    _prepis_fotku nahradí jméno prázdným textem -> „Na snímku . Foto: archiv“."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("I", popisek="[[Na snímku %JMENA%.]] Praha.", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "obama.jpg", "i.jpg", 2)
    v, = _pop(a, f)
    assert meta(f)["popisek"] == "Na snímku Barack Obama. Praha."
    _zapis(f, popisek="Na snímku Barack Obama. Praha. Foto: archiv")
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v["id"], [{"i": i, "co": "ignorovat"}])
    pop = meta(f)["popisek"]
    assert "snímku ." not in pop and "  " not in pop, pop


def test_funkce_je_klub_dvakrat():
    """Hráč ze soupisky bez funkce: funkce(jazyk) vrátí klub -> formát s {popis} i {klub} napíše klub dvakrát."""
    o = Osoba(jmeno="Jan Novák", klub="HC Vítkovice", cislo="17")
    t = formatuj_jmeno("{jmeno} ({popis}, {klub})", o, "Jan Novák", "cs")
    assert t.count("HC Vítkovice") == 1, t


# ---------------------------------------------------------------- ověření, že funguje
def test_poradi_tri_jmen_spojka_zleva():
    assert spoj_jmena(["A", "B", "C"], "(zleva)", "a") == "(zleva) A, B a C"
    assert spoj_jmena(["A"], "(zleva)", "a") == "A"
    assert spoj_jmena(["A", "B"], "", "and") == "A and B"
    assert vypln_popisek("Akce, %DATUM%. %JMENA%", "(zleva) A a B", {"%DATUM%": ""}) == "Akce. (zleva) A a B."
    assert vypln_popisek("[[Na snímku %JMENA%.]] Praha.", "", {}) == "Praha."
    o = Osoba(jmeno="Jan Novák", popisy={"cs": "poslanec"}, strana="ODS")
    assert formatuj_jmeno("{jmeno} ({popis}, {strana})", o, "Jan Novák", "cs") == "Jan Novák (poslanec, ODS)"
    assert formatuj_jmeno("{jmeno} ({popis}, {strana})", o, "Jan Novák", "en") == "Jan Novák (ODS)"
    assert formatuj_jmeno("{jmeno} z {klub}", o, "Jan Novák", "cs") == "Jan Novák"
    assert chybejici_funkce("{jmeno} ({popis})", [o], "en") == ["Jan Novák"]


def test_dve_osoby_zleva_a_klicova_slova():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("J", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], klicova_slova=["politika"])
    f = _kop(DATA / "two_people.jpg", "j.jpg", 2)
    v, = _pop(a, f)
    m = meta(f)
    assert m["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden."
    assert m["osoby"] == ["Barack Obama", "Joe Biden"]
    assert set(m["klicova_slova"]) == {"politika", "Barack Obama", "Joe Biden"}
    # Kontrola: Bidena ignorovat -> zmizí z popisku, Person Shown i klíčových slov
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["osoba"] == "Joe Biden")
    K.uloz(v["id"], [{"i": i, "co": "ignorovat"}])
    m = meta(f)
    assert m["popisek"] == "Na snímku Barack Obama." and m["osoby"] == ["Barack Obama"]
    assert set(m["klicova_slova"]) == {"politika", "Barack Obama"}


def test_mimo_akci_a_neznamy_kontrola_a_oprava():
    """Biden mimo skupiny akce (jiná skupina), Obama v akci. Neznámá tvář -> KONTROLA; oprava v Kontrole KONTROLU sundá."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("K", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "two_people.jpg", "k.jpg", 2)
    v, = _pop(a, f)
    assert v["jmena"] == ["Barack Obama"] and v["kontrola"]
    assert "KONTROLA" in meta(f)["klicova_slova"]
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["problem"])
    K.uloz(v["id"], [{"i": i, "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Sport"}}])
    m = meta(f)
    assert m["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden." and "KONTROLA" not in m["klicova_slova"]


def test_nanecisto_pak_popsat_s_opravou():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("L", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "two_people.jpg", "l.jpg", 4)
    v, = _pop(a, f, nanecisto=True)
    assert meta(f)["popisek"] == "" and meta(f)["osoby"] == []
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s["problem"])
    K.uloz(v["id"], [{"i": i, "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
    assert meta(f)["popisek"] == ""                         # načtená fotka se v Kontrole nezapisuje
    v2, = _pop(a, f, znovu=False)
    m = meta(f)
    assert m["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden." and "KONTROLA" not in m["klicova_slova"]
    assert not v2["kontrola"]


def test_znovu_bez_zmeny_neprida_kontrolu_ani_duplicity():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("M", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "two_people.jpg", "m.jpg", 6)
    _pop(a, f); _pop(a, f)
    m = meta(f)
    assert m["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden."
    assert m["osoby"] == ["Barack Obama", "Joe Biden"] and len(m["klicova_slova"]) == 2


def test_dav_stejny_clovek_jednou():
    """Stejná tvář 2× na fotce (zrcadlená kopie vedle sebe) -> jméno jen jednou, druhá jako neznámá."""
    osoba("Barack Obama", "Politici", DATA / "obama2.jpg")
    a = akce("O", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    img = cv2.imread(str(DATA / "obama.jpg"))
    cv2.imwrite(str(N.VSTUP / "o.jpg"), np.hstack([img, cv2.convertScaleAbs(img, alpha=1, beta=10)]))
    v, = _pop(a, N.VSTUP / "o.jpg")
    assert v["jmena"] == ["Barack Obama"]
    assert meta(N.VSTUP / "o.jpg")["popisek"] == "Na snímku Barack Obama."
    assert v["kontrola"]
